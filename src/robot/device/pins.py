"""Default ESP32 DevKit GPIO map for ST7789 + I2S mic/amp.

Module silk labels SCL/SDA on the LCD are SPI SCK/MOSI — not I2C.
"""

from __future__ import annotations

from dataclasses import dataclass


# 1.69" ST7789 round-rect panel — landscape after setRotation(1).
# Native init is init(240, 280); rotation 1 → 280×240.
ST7789_WIDTH = 280
ST7789_HEIGHT = 240

# Shared voice sample rate for firmware + host pipeline.
AUDIO_SAMPLE_RATE = 16_000


@dataclass(frozen=True)
class St7789Esp32Pins:
    """VSPI-friendly defaults for a 38-pin ESP32-WROOM DevKit."""

    sck: int = 18  # module SCL
    mosi: int = 23  # module SDA
    cs: int = 5
    dc: int = 2
    res: int = 17
    blk: int = 32
    # No MISO — panel is write-only.

    def as_table_rows(self) -> list[tuple[str, str, str]]:
        """(module_pin, signal, gpio_label) rows for docs / CLI."""
        return [
            ("GND", "Ground", "GND"),
            ("VCC", "3.3 V power", "3V3"),
            ("SCL", "SPI SCK", str(self.sck)),
            ("SDA", "SPI MOSI", str(self.mosi)),
            ("RES", "Reset", str(self.res)),
            ("DC", "Data/Command", str(self.dc)),
            ("CS", "Chip Select", str(self.cs)),
            ("BLK", "Backlight", str(self.blk)),
        ]


@dataclass(frozen=True)
class Inmp441Esp32Pins:
    """INMP441 I2S mic — I2S port 0 RX. Tie L/R to GND.

    Verified on hardware: SD must be GPIO 34 (GPIO 33 was silent).
    Capture uses I2S_CHANNEL_FMT_RIGHT_LEFT at 16 kHz / 32-bit.
    """

    bclk: int = 26
    ws: int = 25
    sd: int = 34
    # L/R → GND, VDD → 3V3, GND → GND

    def as_table_rows(self) -> list[tuple[str, str, str]]:
        return [
            ("VDD", "3.3 V power", "3V3"),
            ("GND", "Ground", "GND"),
            ("L/R", "Left select", "GND"),
            ("WS", "Word select / LRCLK", str(self.ws)),
            ("SCK", "Bit clock / BCLK", str(self.bclk)),
            ("SD", "Data out", str(self.sd)),
        ]


@dataclass(frozen=True)
class Max98357aEsp32Pins:
    """MAX98357A I2S amp — I2S port 1 TX. VIN from 5 V USB rail.

    This module stays muted unless SD is driven HIGH (GPIO 13).
    """

    bclk: int = 27
    lrc: int = 14
    din: int = 22
    sd_en: int = 13  # amp SD → GPIO, firmware drives HIGH
    # VIN → 5V, GND → GND; speaker across + / − (4 Ω 3 W)

    def as_table_rows(self) -> list[tuple[str, str, str]]:
        return [
            ("VIN", "5 V power", "5V"),
            ("GND", "Ground", "GND"),
            ("BCLK", "Bit clock", str(self.bclk)),
            ("LRC", "Word select / LRCLK", str(self.lrc)),
            ("DIN", "Data in", str(self.din)),
            ("SD", "Shutdown / enable (HIGH=on)", str(self.sd_en)),
            ("+", "Speaker +", "speaker +"),
            ("−", "Speaker −", "speaker −"),
        ]


DEFAULT_ST7789_PINS = St7789Esp32Pins()
DEFAULT_INMP441_PINS = Inmp441Esp32Pins()
DEFAULT_MAX98357A_PINS = Max98357aEsp32Pins()
