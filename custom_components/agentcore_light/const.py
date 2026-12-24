"""AgentCore Light constants."""

DOMAIN = "agentcore_light"
UART_SERVICE = "6e400001-b5a3-f393-e0a9-e50e24dcca9e"
WRITE_UUID = "6e400002-b5a3-f393-e0a9-e50e24dcca9e"
NOTIFY_UUID = "6e400003-b5a3-f393-e0a9-e50e24dcca9e"
EFFECTS = ["Solid", "Blink", "Breathe"]
CHANNELS = {"red": "R", "yellow": "Y", "green": "G"}
BUZZER_SETTINGS = {
    "buzzer_volume": (0, 100, 10),
    "beep_frequency": (95, 10000, 2700),
    "beep_duration": (20, 60000, 200),
}
