# Ollama TUI Monitor

An elegant, htop-inspired Terminal User Interface (TUI) to monitor system performance (CPU cores, RAM usage, CPU temperature) and active Ollama LLM models. Optimized to run seamlessly on a **Raspberry Pi 5** (as well as standard Linux, macOS, and Windows environments).

## Features

- **Htop-Style System Meters**: Visual bar graphs displaying real-time per-core CPU utilization, RAM usage, and Swap memory.
- **Raspberry Pi 5 Optimization**: Automatically reads SoC temperature via `sysfs` or `vcgencmd`.
- **GPU Auto-Detection**: Displays NVIDIA GPU load, temperature, and VRAM allocation dynamically only if an NVIDIA card is present (gracefully hidden on Raspberry Pi 5).
- **Ollama Loaded Models**: Direct integration with Ollama's local API (`/api/ps`) to display running models, their VRAM size allocation, quantization level, and time-to-live (TTL).
- **Process List**: Tracks all system processes running Ollama, reporting their individual CPU and memory usage.
- **Offline Resiliency**: Gracefully handles Ollama API disconnection, showing a disconnected status and auto-reconnecting once the server comes online.

## Installation

### 1. Prerequisites
Ensure you have Python 3 (Python 3.8+) installed. On a Raspberry Pi running Raspberry Pi OS (Debian Bookworm):
```bash
sudo apt update
sudo apt install python3-pip python3-venv -y
```

### 2. Set Up Virtual Environment & Dependencies
Create a virtual environment, activate it, and install dependencies:

**Linux / macOS / Raspberry Pi**:
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

**Windows**:
```cmd
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## Running the Monitor

Simply execute the script:
```bash
python monitor.py
```

### Key Bindings
- `q`: Quit the application.
- `r`: Force a manual refresh of the metrics.
