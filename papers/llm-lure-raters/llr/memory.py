"""Free memory on this machine, and the rule that decides whether a model may be loaded."""
from __future__ import annotations
import re
import subprocess
GIB = 1024 ** 3
TOTAL_PATTERN = re.compile('The system has (\\d+) ')
FREE_PATTERN = re.compile('System-wide memory free percentage: (\\d+)%')
LOAD_FACTOR = 1.15

def parse_memory_pressure(text: str) -> int:
    total, free = (TOTAL_PATTERN.search(text), FREE_PATTERN.search(text))
    if not total or not free:
        raise ValueError('memory_pressure output lacks the total or the free percentage')
    percent = int(free.group(1))
    if percent > 100:
        raise ValueError('free percentage above 100')
    return int(total.group(1)) * percent // 100

def available_bytes() -> int:
    output = subprocess.run(['memory_pressure', '-Q'], check=True, capture_output=True, text=True).stdout
    return parse_memory_pressure(output)

def bytes_needed(model_bytes: int, reserve_bytes: int) -> int:
    if model_bytes < 0 or reserve_bytes < 0:
        raise ValueError('sizes must not be negative')
    return int(model_bytes * LOAD_FACTOR) + reserve_bytes

def may_load(available: int, model_bytes: int, reserve_bytes: int) -> bool:
    return available >= bytes_needed(model_bytes, reserve_bytes)
