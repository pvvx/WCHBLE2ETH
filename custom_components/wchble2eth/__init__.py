"""The WCHBLE2ETH integration."""
from __future__ import annotations

import logging
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.components.bluetooth import async_register_scanner

from .const import CONF_IP_ADDRESS, DOMAIN
from .scanner import WCHBLE2ETHScanner

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up WCHBLE2ETH from a config entry."""
    device_registry = dr.async_get(hass)
    ip_address = entry.data[CONF_IP_ADDRESS]
    
    # Создаём устройство в реестре
    device_entry = device_registry.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, entry.entry_id)},
        name=f"WCHBLE2ETH {ip_address}",
        manufacturer="WCH",
        model="WCHBLE2ETH",
    )
    
    # Инициализируем сканер
    scanner = WCHBLE2ETHScanner(hass, entry, ip_address)
    
    # Регистрируем сканер в нативной интеграции Bluetooth
    unregister_callback = async_register_scanner(
        hass,
        scanner,
        connection_slots=0,
        source_domain=DOMAIN,
        source_model="CH32V208W ADV2ETH",
        source_config_entry_id=entry.entry_id,
        source_device_id=device_entry.id,
    )
    
    await scanner.async_setup()
    
    # Сохраняем функции очистки
    entry.async_on_unload(unregister_callback)
    entry.async_on_unload(scanner.async_stop)
    
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    return True