import unittest
from unittest.mock import patch, mock_open, MagicMock
import subprocess
import requests
import psutil

# Import helper functions from monitor.py
from monitor import (
    get_cpu_temp,
    get_nvidia_gpu_info,
    get_ollama_models,
    get_ollama_processes,
    make_htop_bar
)

class TestMonitorHelpers(unittest.TestCase):

    @patch("os.path.exists")
    @patch("builtins.open", new_callable=mock_open, read_data="45000\n")
    def test_get_cpu_temp_sysfs(self, mock_file, mock_exists):
        # Case 1: sysfs thermal zone exists
        mock_exists.return_value = True
        temp = get_cpu_temp()
        self.assertEqual(temp, "45.0°C")
        mock_file.assert_called_once_with("/sys/class/thermal/thermal_zone0/temp", "r")

    @patch("os.path.exists")
    @patch("subprocess.run")
    def test_get_cpu_temp_vcgencmd(self, mock_run, mock_exists):
        # Case 2: sysfs does not exist, vcgencmd succeeds
        mock_exists.return_value = False
        
        mock_result = MagicMock()
        mock_result.returncode = 0
        mock_result.stdout = "temp=52.3'C\n"
        mock_run.return_value = mock_result

        temp = get_cpu_temp()
        self.assertEqual(temp, "52.3°C")
        mock_run.assert_called_once_with(["vcgencmd", "measure_temp"], capture_output=True, text=True, timeout=1)

    @patch("os.path.exists")
    @patch("subprocess.run")
    def test_get_cpu_temp_failure(self, mock_run, mock_exists):
        # Case 3: Both methods fail
        mock_exists.return_value = False
        mock_run.side_effect = Exception("command not found")
        
        temp = get_cpu_temp()
        self.assertEqual(temp, "N/A")

    @patch("subprocess.run")
    def test_get_nvidia_gpu_info_success(self, mock_run):
        mock_result = MagicMock()
        mock_result.returncode = 0
        # Output format: utilization.gpu, memory.used, memory.total, temperature.gpu, name
        mock_result.stdout = "35, 4096, 8192, 68, NVIDIA GeForce RTX 3060\n"
        mock_run.return_value = mock_result

        gpu_info = get_nvidia_gpu_info()
        self.assertTrue(gpu_info["present"])
        self.assertEqual(gpu_info["name"], "NVIDIA GeForce RTX 3060")
        self.assertEqual(gpu_info["util"], 35.0)
        self.assertEqual(gpu_info["mem_used"], 4096.0)
        self.assertEqual(gpu_info["mem_total"], 8192.0)
        self.assertEqual(gpu_info["temp"], 68.0)

    @patch("subprocess.run")
    def test_get_nvidia_gpu_info_failure(self, mock_run):
        mock_run.side_effect = Exception("nvidia-smi not available")
        gpu_info = get_nvidia_gpu_info()
        self.assertFalse(gpu_info["present"])

    @patch("requests.get")
    def test_get_ollama_models_success(self, mock_get):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "models": [
                {
                    "name": "llama3:latest",
                    "size": 4700000000,
                    "size_vram": 4700000000,
                    "details": {"quantization_level": "Q4_0"},
                    "expires_at": "2026-06-26T12:05:00.123456Z"
                }
            ]
        }
        mock_get.return_value = mock_response

        models, online = get_ollama_models()
        self.assertTrue(online)
        self.assertEqual(len(models), 1)
        self.assertEqual(models[0]["name"], "llama3:latest")

    @patch("requests.get")
    def test_get_ollama_models_failure(self, mock_get):
        mock_get.side_effect = requests.RequestException("connection refused")
        models, online = get_ollama_models()
        self.assertFalse(online)
        self.assertEqual(models, [])

    @patch("psutil.process_iter")
    def test_get_ollama_processes(self, mock_process_iter):
        # Create a mock process
        mock_proc = MagicMock()
        mock_proc.info = {
            "pid": 1234,
            "name": "ollama_runner.exe",
            "cpu_percent": 12.5,
            "memory_info": MagicMock(rss=104857600), # 100 MB
            "status": "running"
        }
        mock_process_iter.return_value = [mock_proc]

        processes = get_ollama_processes()
        self.assertEqual(len(processes), 1)
        self.assertEqual(processes[0]["pid"], 1234)
        self.assertEqual(processes[0]["name"], "ollama_runner.exe")
        self.assertEqual(processes[0]["cpu"], 12.5)
        self.assertEqual(processes[0]["mem"], 100.0) # 100MB

    def test_make_htop_bar(self):
        # Test under 50% (green)
        bar_green = make_htop_bar("Test", 20.0, "Info", bar_width=10)
        self.assertIn("green", bar_green)
        self.assertIn("||[/green]        ", bar_green)

        # Test under 80% (yellow)
        bar_yellow = make_htop_bar("Test", 60.0, "Info", bar_width=10)
        self.assertIn("yellow", bar_yellow)
        self.assertIn("||||||[/yellow]    ", bar_yellow)

        # Test above 80% (red)
        bar_red = make_htop_bar("Test", 90.0, "Info", bar_width=10)
        self.assertIn("red", bar_red)
        self.assertIn("|||||||||[/red] ", bar_red)

if __name__ == "__main__":
    unittest.main()
