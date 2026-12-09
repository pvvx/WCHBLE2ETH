"""WCHBLE2ETH Bluetooth Scanner."""
from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

from homeassistant.components.bluetooth import BaseHaRemoteScanner
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import CONF_IP_ADDRESS, CONF_PORT, DEFAULT_PORT

_LOGGER = logging.getLogger(__name__)


class WCHBLE2ETHScanner(BaseHaRemoteScanner):
    """Scanner for WCHBLE2ETH."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        source: str,
    ) -> None:
        """Initialize the scanner."""
        super().__init__(
            source=source,
            adapter=source,
            connector=None,
            connectable=False,
        )
        self.hass = hass
        self.entry = entry
        self._ip_address = entry.data[CONF_IP_ADDRESS]
        self._port = entry.data.get(CONF_PORT, DEFAULT_PORT)
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._connect_task: asyncio.Task | None = None
        self._running = True

    async def async_setup(self) -> None:
        """Set up the scanner."""
        super().async_setup()
        self._connect_task = self.hass.async_create_background_task(
            self._connect_loop(), "wchble2eth_connect_loop"
        )

    async def async_stop(self) -> None:
        """Stop the scanner."""
        self._running = False
        if self._connect_task:
            self._connect_task.cancel()
            try:
                await self._connect_task
            except asyncio.CancelledError:
                pass
        if self._writer:
            self._writer.close()
            try:
                await self._writer.wait_closed()
            except Exception:
                pass
            self._writer = None
            self._reader = None

    async def _connect_loop(self) -> None:
        """Main connection loop with auto-reconnect."""
        while self._running:
            try:
                _LOGGER.debug("Connecting to %s:%s", self._ip_address, self._port)
                self._reader, self._writer = await asyncio.wait_for(
                    asyncio.open_connection(self._ip_address, self._port),
                    timeout=10.0,
                )
                _LOGGER.info("Connected to WCHBLE2ETH at %s:%s", self._ip_address, self._port)
                await self._read_loop()
            except asyncio.CancelledError:
                break
            except Exception as err:
                _LOGGER.warning("Connection failed to %s:%s: %s. Retrying in 5s...", self._ip_address, self._port, err)
                await asyncio.sleep(5.0)
            finally:
                if self._writer:
                    self._writer.close()
                    try:
                        await self._writer.wait_closed()
                    except Exception:
                        pass
                    self._writer = None
                    self._reader = None

    async def _read_loop(self) -> None:
        """Read data from the TCP stream."""
        assert self._reader is not None
        buffer = bytearray()
        
        # Таймер для отслеживания потери синхронизации (обработанных пакетов)
        last_packet_time = time.monotonic()
        
        while self._running:
            try:
                # ИСПРАВЛЕНО: Таймаут чтения установлен на 3 минуты (180 сек).
                # Если сокет молчит дольше этого времени, считаем соединение потерянным.
                data = await asyncio.wait_for(
                    self._reader.read(1460 * 2), # Буфер равен 2 * TCP MSS устройства
                    timeout=180.0
                )
                
                if not data:
                    _LOGGER.debug("Connection closed by device")
                    break
                
                buffer.extend(data)
                
                processed_any = False
                # Process all complete frames in the buffer
                while len(buffer) >= 10:
                    adv_data_size = buffer[0]
                    frame_size = adv_data_size + 10
                    
                    if len(buffer) < frame_size:
                        break  # Wait for more data
                    
                    frame = bytes(buffer[:frame_size])
                    buffer = buffer[frame_size:]
                    
                    self._process_frame(frame)
                    processed_any = True

                # Обновляем время последнего успешного пакета
                if processed_any:
                    last_packet_time = time.monotonic()

                # ИСПРАВЛЕНО: Проверка на потерю блочной синхронизации.
                # Если за 5 минут (300 сек) не было обработано ни одного корректного пакета,
                # принудительно разрываем соединение для пересинхронизации.
                elif time.monotonic() - last_packet_time > 300.0:
                    _LOGGER.warning("Sync lost: No valid packets processed for 5 minutes. Reconnecting...")
                    break
                    
            except asyncio.TimeoutError:
                # Сработал 3-минутный таймаут чтения из сокета
                _LOGGER.warning("Socket read timeout (3 min). Reconnecting...")
                break
            except asyncio.CancelledError:
                break
            except Exception as err:
                _LOGGER.warning("Error reading from WCHBLE2ETH: %s", err)
                break

    def _process_frame(self, frame: bytes) -> None:
        """Process a single BLE advertisement frame."""
        # Byte 3: RSSI (signed 8-bit integer)
        rssi = frame[3]
        if rssi > 127:
            rssi -= 256
            
        # Bytes 4..9: MAC address (stored in reverse order in the frame)
        mac_bytes = frame[4:10]
        address = ":".join(f"{b:02X}" for b in reversed(mac_bytes))
        
        # Bytes 10..: BLE advertisement data structure (raw payload)
        raw_adv_data = frame[10:]
        
        # Используем _async_on_raw_advertisement для корректной передачи raw-данных
        self._async_on_raw_advertisement(
            address,
            rssi,
            raw_adv_data,
            {"source": "wchble2eth"},  # details
            time.monotonic(),          # timestamp
        )

    async def async_diagnostics(self) -> dict[str, Any]:
        """Return diagnostic information about the scanner."""
        return await super().async_diagnostics() | {
            "type": self.__class__.__name__,
            "ip_address": self._ip_address,
            "port": self._port,
        }