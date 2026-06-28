import os
import sys
import time
import subprocess
import requests
import psutil
from datetime import datetime

from textual.app import App, ComposeResult
from textual.containers import Container, Horizontal, Vertical, Grid
from textual.widgets import Footer, Static, DataTable, Label
from textual.reactive import reactive

# Cache variables for CPU temperature
_last_cpu_temp = "N/A"
_last_cpu_temp_time = 0

# Helper function to get CPU temperature (cross-platform)
def get_cpu_temp() -> str:
    global _last_cpu_temp, _last_cpu_temp_time
    now = time.time()
    # Cache temperature for 2 seconds to avoid blocking the UI with slow WMI queries
    if now - _last_cpu_temp_time < 2.0:
        return _last_cpu_temp

    def _fetch_temp():
        # 0. Try psutil (works on Linux/some macOS)
        if hasattr(psutil, "sensors_temperatures"):
            try:
                temps = psutil.sensors_temperatures()
                if temps:
                    for name, entries in temps.items():
                        for entry in entries:
                            if entry.current:
                                return f"{entry.current:.1f}°C"
            except Exception:
                pass

        # 1. Try sysfs (Linux/Raspberry Pi thermal zone)
        try:
            if os.path.exists("/sys/class/thermal/thermal_zone0/temp"):
                with open("/sys/class/thermal/thermal_zone0/temp", "r") as f:
                    temp_raw = f.read().strip()
                    return f"{float(temp_raw) / 1000.0:.1f}°C"
        except Exception:
            pass
            
        # 2. Try vcgencmd (Raspberry Pi specific fallback)
        try:
            res = subprocess.run(["vcgencmd", "measure_temp"], capture_output=True, text=True, timeout=1)
            if res.returncode == 0:
                return res.stdout.strip().replace("temp=", "").replace("'C", "°C")
        except Exception:
            pass

        # 3. Try Windows WMI via powershell
        if os.name == "nt":
            try:
                res = subprocess.run(
                    ["powershell", "-NoProfile", "-Command", "Get-CimInstance -Namespace root/wmi -ClassName MSAcpi_ThermalZoneTemperature | Select-Object -ExpandProperty CurrentTemperature"],
                    capture_output=True, text=True, timeout=1, creationflags=0x08000000
                )
                if res.returncode == 0:
                    lines = [float(x.strip()) for x in res.stdout.strip().split('\n') if x.strip().isdigit()]
                    if lines:
                        celsius = (sum(lines) / len(lines) / 10.0) - 273.15
                        return f"{celsius:.1f}°C"
            except Exception:
                pass

        return "N/A"

    _last_cpu_temp = _fetch_temp()
    _last_cpu_temp_time = now
    return _last_cpu_temp

# Helper function to get NVIDIA GPU info (if present)
def get_nvidia_gpu_info():
    try:
        res = subprocess.run(
            ["nvidia-smi", "--query-gpu=utilization.gpu,memory.used,memory.total,temperature.gpu,name", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=1
        )
        if res.returncode == 0:
            parts = res.stdout.strip().split("\n")[0].split(",")
            gpu_util = float(parts[0].strip())
            mem_used = float(parts[1].strip())
            mem_total = float(parts[2].strip())
            temp = float(parts[3].strip())
            name = parts[4].strip()
            return {
                "present": True,
                "name": name,
                "util": gpu_util,
                "mem_used": mem_used,
                "mem_total": mem_total,
                "temp": temp
            }
    except Exception:
        pass
    return {"present": False}

# Helper function to query Ollama API for running models
def get_ollama_models(url="http://localhost:11434"):
    try:
        res = requests.get(f"{url}/api/ps", timeout=1.5)
        if res.status_code == 200:
            return res.json().get("models", []), True
    except Exception:
        pass
    return [], False

# Helper function to get Ollama process list
def get_ollama_processes():
    ollama_procs = []
    # Fetch first cpu_percent check (to initialize it, psutil requires it)
    for proc in psutil.process_iter(['pid', 'name', 'cpu_percent', 'memory_info', 'status']):
        try:
            name = proc.info['name'] or ''
            name_lower = name.lower()
            if 'ollama' in name_lower:
                cpu = proc.info['cpu_percent'] or 0.0
                mem = proc.info['memory_info'].rss / (1024 * 1024) if proc.info['memory_info'] else 0.0  # MB
                ollama_procs.append({
                    "pid": proc.info['pid'],
                    "name": name,
                    "cpu": cpu,
                    "mem": mem,
                    "status": proc.info['status'] or 'N/A'
                })
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue
    return ollama_procs

def make_htop_bar(label: str, percent: float, info_str: str, bar_width: int = 25) -> str:
    # Scale percent safely
    percent = max(0.0, min(100.0, percent))
    filled = int((percent / 100.0) * bar_width)
    
    if percent < 50.0:
        color = "green"
    elif percent < 80.0:
        color = "yellow"
    else:
        color = "red"
        
    bar_chars = "|" * filled
    spaces = " " * (bar_width - filled)
    return f"[bold]{label:6}[/bold] [{color}][[{bar_chars}{spaces}][/{color}] [bold {color}]{percent:5.1f}%[/] {info_str}"

class HeaderWidget(Static):
    """Custom Header displaying System status and Ollama offline/online status."""
    
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.ollama_online = False
        self.cpu_temp = "N/A"

    def update_status(self, online: bool, temp: str):
        self.ollama_online = online
        self.cpu_temp = temp
        self.update(self.render_content())

    def render_content(self) -> str:
        status_str = "[bold green]ONLINE[/]" if self.ollama_online else "[bold red]OFFLINE[/]"
        temp_color = "red" if (self.cpu_temp != "N/A" and float(self.cpu_temp.replace("°C", "")) > 75) else "green"
        temp_str = f"[{temp_color}]{self.cpu_temp}[/{temp_color}]" if self.cpu_temp != "N/A" else "N/A"
        
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        return (
            f"[bold cyan]▲ ANTIGRAVITY OLLAMA MONITOR[/]  "
            f"|  Ollama API: {status_str}  "
            f"|  CPU Temp: [bold]{temp_str}[/bold]  "
            f"|  Time: {now}"
        )

    def render(self):
        return self.render_content()

class SystemMeters(Static):
    """Htop-like system resource meters for CPU cores and Memory."""
    
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        # Initialize cpu_percent once to avoid 0.0 values on first call
        psutil.cpu_percent(percpu=True)

    def update_meters(self, cpu_temp="N/A"):
        # Gather CPU per-core usage
        cpu_percentages = psutil.cpu_percent(percpu=True)
        # Gather Memory usage
        mem = psutil.virtual_memory()
        swap = psutil.swap_memory()
        gpu = get_nvidia_gpu_info()
        
        lines = []
        
        # CPU cores (rendered in a grid/two columns if possible, but let's make a clean layout)
        temp_str = f" - {cpu_temp}" if cpu_temp != "N/A" else ""
        lines.append(f"[bold underline green]CPU Cores{temp_str}[/]")
        for i, pct in enumerate(cpu_percentages):
            lines.append(make_htop_bar(f"Core {i}", pct, ""))
            
        lines.append("")
        lines.append("[bold underline green]Memory[/]")
        
        # System Memory Info
        mem_used_gb = mem.used / (1024**3)
        mem_total_gb = mem.total / (1024**3)
        mem_info = f"({mem_used_gb:.1f}G / {mem_total_gb:.1f}G)"
        lines.append(make_htop_bar("RAM", mem.percent, mem_info))
        
        # Swap memory Info
        if swap.total > 0:
            swap_used_gb = swap.used / (1024**3)
            swap_total_gb = swap.total / (1024**3)
            swap_info = f"({swap_used_gb:.1f}G / {swap_total_gb:.1f}G)"
            lines.append(make_htop_bar("Swap", swap.percent, swap_info))

        # GPU info if present
        if gpu["present"]:
            lines.append("")
            lines.append(f"[bold underline green]GPU: {gpu['name']}[/]")
            gpu_mem_used_gb = gpu["mem_used"] / 1024
            gpu_mem_total_gb = gpu["mem_total"] / 1024
            gpu_info = f"({gpu_mem_used_gb:.1f}G / {gpu_mem_total_gb:.1f}G) - {gpu['temp']}°C"
            lines.append(make_htop_bar("GPU", gpu["util"], gpu_info))
            
        self.update("\n".join(lines))

class OllamaMonitorApp(App):
    """Ollama System Monitor Textual TUI Application."""
    
    CSS = """
    Screen {
        background: #0f1419;
        color: #e6e6e6;
    }
    HeaderWidget {
        background: #1a2333;
        color: #ffffff;
        padding: 1 2;
        dock: top;
        height: 3;
        border-bottom: double #2a3b5c;
    }
    #main-container {
        layout: grid;
        grid-size: 2 1;
        grid-columns: 1fr 1fr;
        padding: 1;
    }
    #left-panel {
        border: solid #2a3b5c;
        padding: 1;
        margin-right: 1;
    }
    #right-panel {
        layout: grid;
        grid-size: 1 2;
        grid-rows: 1fr 1fr;
    }
    .table-container {
        border: solid #2a3b5c;
        padding: 1;
        margin-bottom: 1;
    }
    .section-title {
        color: #00ffcc;
        text-style: bold;
        margin-bottom: 1;
    }
    Footer {
        background: #1a2333;
        color: #8a9a86;
    }
    """

    BINDINGS = [
        ("q", "quit", "Quit"),
        ("r", "refresh", "Manual Refresh")
    ]

    def compose(self) -> ComposeResult:
        yield HeaderWidget(id="header")
        with Container(id="main-container"):
            # Left panel with CPU & Memory bars
            yield SystemMeters(id="left-panel")
            
            # Right panel with Tables
            with Vertical(id="right-panel"):
                # Models Table Container
                with Vertical(classes="table-container"):
                    yield Label("LOADED MODELS IN VRAM/RAM", classes="section-title")
                    yield DataTable(id="models-table")
                
                # Processes Table Container
                with Vertical(classes="table-container"):
                    yield Label("OLLAMA SYSTEM PROCESSES", classes="section-title")
                    yield DataTable(id="processes-table")
        yield Footer()

    def on_mount(self) -> None:
        # Initialize Tables
        models_table = self.query_one("#models-table", DataTable)
        models_table.add_columns("Model Name", "VRAM Usage", "Total Size", "Quantization", "Expires")
        models_table.cursor_type = "row"

        procs_table = self.query_one("#processes-table", DataTable)
        procs_table.add_columns("PID", "Process Name", "CPU %", "Memory (MB)", "Status")
        procs_table.cursor_type = "row"

        # Start periodic updates
        self.update_data()
        self.set_interval(1.5, self.update_data)

    def update_data(self) -> None:
        # 1. Update Header and System resource meters
        header = self.query_one("#header", HeaderWidget)
        meters = self.query_one("#left-panel", SystemMeters)
        
        models, online = get_ollama_models()
        temp = get_cpu_temp()
        
        header.update_status(online, temp)
        meters.update_meters(temp)
        
        # 2. Update Loaded Models Table
        models_table = self.query_one("#models-table", DataTable)
        models_table.clear()
        
        if online:
            if not models:
                models_table.add_row("No models loaded", "-", "-", "-", "-")
            for model in models:
                name = model.get("name", "N/A")
                details = model.get("details", {})
                quant = details.get("quantization_level", "N/A")
                
                size_vram = model.get("size_vram", 0) / (1024**3)
                size_total = model.get("size", 0) / (1024**3)
                
                expires_at = model.get("expires_at", "N/A")
                # Parse expiration to readable format if possible
                if expires_at != "N/A":
                    try:
                        # Extract first part: 2026-06-26T12:05:00
                        exp_parsed = expires_at.split(".")[0].replace("T", " ")
                    except Exception:
                        exp_parsed = expires_at
                else:
                    exp_parsed = "Never"
                    
                models_table.add_row(
                    name,
                    f"{size_vram:.2f} GB",
                    f"{size_total:.2f} GB",
                    quant,
                    exp_parsed
                )
        else:
            models_table.add_row("[bold red]Ollama unreachable[/]", "-", "-", "-", "-")

        # 3. Update Processes Table
        procs_table = self.query_one("#processes-table", DataTable)
        procs_table.clear()
        
        processes = get_ollama_processes()
        if not processes:
            procs_table.add_row("No active Ollama processes", "-", "-", "-", "-")
        else:
            for p in processes:
                procs_table.add_row(
                    str(p["pid"]),
                    p["name"],
                    f"{p['cpu']:.1f}%",
                    f"{p['mem']:.1f} MB",
                    p["status"].upper()
                )

    def action_refresh(self) -> None:
        """Manually trigger data refresh."""
        self.update_data()

if __name__ == "__main__":
    app = OllamaMonitorApp()
    app.run()
