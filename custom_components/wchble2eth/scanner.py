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
        
        while self._running:
            try:
                data = await self._reader.read(2048)
                if not data:
                    _LOGGER.debug("Connection closed by device")
                    break
                
                buffer.extend(data)
                
                # Process all complete frames in the buffer
                while len(buffer) >= 10:
                    adv_data_size = buffer[0]
                    frame_size = adv_data_size + 10
                    
                    if len(buffer) < frame_size:
                        break  # Wait for more data
                    
                    frame = bytes(buffer[:frame_size])
                    buffer = buffer[frame_size:]
                    
                    self._process_frame(frame)
                    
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
        
        # Bytes 10..: BLE advertisement data structure
        raw_adv_data = frame[10:]
        
        name, service_uuids, service_data, manufacturer_data = self._parse_adv_data(raw_adv_data)
        
        self._async_on_advertisement(
            address,
            rssi,
            name,
            service_uuids,
            service_data,
            manufacturer_data,
            None,  # tx_power
            {"source": "wchble2eth"},  # details
            time.monotonic(),  # advertisement_monotonic_time
        )

    def _parse_adv_data(self, raw_data: bytes) -> tuple[str | None, list[str], dict[str, bytes], dict[int, bytes]]:
        """Parse BLE GAP Advertisement Data (AD) structures."""
        service_uuids = []
        service_data = {}
        manufacturer_data = {}
        name = None
        
        idx = 0
        while idx < len(raw_data):
            length = raw_data[idx]
            if length == 0:
                break
            if idx + 1 >= len(raw_data):
                break
                
            ad_type = raw_data[idx + 1]
            ad_data = raw_data[idx + 2 : idx + 1 + length]
            
            if ad_type in (0x08, 0x09):  # Shortened or Complete Local Name
                try:
                    name = ad_data.decode('utf-8')
                except UnicodeDecodeError:
                    pass
            elif ad_type in (0x02, 0x03):  # 16-bit Service UUIDs
                for i in range(0, len(ad_data), 2):
                    if i + 1 < len(ad_data):
                        # Little-endian: младший байт первый
                        uuid16 = (ad_data[i+1] << 8) | ad_data[i]
                        # Преобразуем в 128-битный UUID по стандартному шаблону
                        uuid = f"0000{uuid16:04x}-0000-1000-8000-00805f9b34fb"
                        if uuid not in service_uuids:
                            service_uuids.append(uuid)
            elif ad_type in (0x04, 0x05):  # 32-bit Service UUIDs
                for i in range(0, len(ad_data), 4):
                    if i + 3 < len(ad_data):
                        # Little-endian
                        uuid32 = (ad_data[i+3] << 24) | (ad_data[i+2] << 16) | (ad_data[i+1] << 8) | ad_data[i]
                        uuid = f"{uuid32:08x}-0000-1000-8000-00805f9b34fb"
                        if uuid not in service_uuids:
                            service_uuids.append(uuid)
            elif ad_type in (0x06, 0x07):  # 128-bit Service UUIDs
                for i in range(0, len(ad_data), 16):
                    if i + 15 < len(ad_data):
                        chunk = ad_data[i:i+16]
                        # 128-битные UUID в BLE передаются в little-endian формате
                        uuid = (
                            f"{chunk[3]:02x}{chunk[2]:02x}{chunk[1]:02x}{chunk[0]:02x}-"
                            f"{chunk[5]:02x}{chunk[4]:02x}-"
                            f"{chunk[7]:02x}{chunk[6]:02x}-"
                            f"{chunk[8]:02x}{chunk[9]:02x}-"
                            f"{chunk[10]:02x}{chunk[11]:02x}{chunk[12]:02x}{chunk[13]:02x}{chunk[14]:02x}{chunk[15]:02x}"
                        )
                        if uuid not in service_uuids:
                            service_uuids.append(uuid)
            elif ad_type == 0x16:  # 16-bit Service Data
                if len(ad_data) >= 2:
                    # Little-endian
                    uuid16 = (ad_data[1] << 8) | ad_data[0]
                    uuid = f"0000{uuid16:04x}-0000-1000-8000-00805f9b34fb"
                    service_data[uuid] = ad_data[2:]
            elif ad_type == 0x20:  # 32-bit Service Data
                if len(ad_data) >= 4:
                    # Little-endian
                    uuid32 = (ad_data[3] << 24) | (ad_data[2] << 16) | (ad_data[1] << 8) | ad_data[0]
                    uuid = f"{uuid32:08x}-0000-1000-8000-00805f9b34fb"
                    service_data[uuid] = ad_data[4:]
            elif ad_type == 0x21:  # 128-bit Service Data
                if len(ad_data) >= 16:
                    chunk = ad_data[:16]
                    uuid = (
                        f"{chunk[3]:02x}{chunk[2]:02x}{chunk[1]:02x}{chunk[0]:02x}-"
                        f"{chunk[5]:02x}{chunk[4]:02x}-"
                        f"{chunk[7]:02x}{chunk[6]:02x}-"
                        f"{chunk[8]:02x}{chunk[9]:02x}-"
                        f"{chunk[10]:02x}{chunk[11]:02x}{chunk[12]:02x}{chunk[13]:02x}{chunk[14]:02x}{chunk[15]:02x}"
                    )
                    service_data[uuid] = ad_data[16:]
            elif ad_type == 0xFF:  # Manufacturer Specific Data
                if len(ad_data) >= 2:
                    company_id = (ad_data[1] << 8) | ad_data[0]
                    manufacturer_data[company_id] = ad_data[2:]
                    
            idx += length + 1
            
        return name, service_uuids, service_data, manufacturer_data

    async def async_diagnostics(self) -> dict[str, Any]:
        """Return diagnostic information about the scanner."""
        return await super().async_diagnostics() | {
            "type": self.__class__.__name__,
            "ip_address": self._ip_address,
            "port": self._port,
        }