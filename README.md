# WCHBLE2ETH Proxy — Home Assistant Integration

<img width="420" height="391" alt="image" src="https://github.com/user-attachments/assets/594c999b-4a98-462e-957f-a8410c425d22" />

Кастомная интеграция для [ADV2ETH](https://github.com/pvvx/WCHBLE2ETH/tree/master/adv2eth) (CH32V208W), позволяющая принимать поток BLE-реклам по Ethernet TCP/IP напрямую в стек Bluetooth (`habluetooth`) Home Assistant.

Поддерживает автоматическое обнаружение BLE устройств, включая **LE Long Range (Coded PHY)**.

## Установка через HACS

1. Откройте **HACS → Интеграции → ⋮ (меню в правом верхнем углу) → Пользовательские репозитории**.
2. Вставьте ссылку на этот репозиторий и выберите категорию **Интеграция (Integration)**.
3. Установите **WCHBLE2ETH Proxy** и перезапустите Home Assistant.

## Настройка и изменение параметров

1. Убедитесь, что в Home Assistant включен стандартный компонент `bluetooth` (включен по умолчанию через `default_config:`).
2. Перейдите в **Настройки → Устройства и службы → Добавить интеграцию**.
3. Найдите **WCHBLE2ETH Proxy**.
4. Укажите IP-адрес платы CH32V208W и порт (по умолчанию `1000`).
5. Изменить IP-адрес, порт или параметр фильтрации можно в любой момент через кнопку **Настроить (Configure)** на карточке интеграции — перезагрузка произойдет автоматически.

<img width="460" height="344" alt="image" src="https://github.com/user-attachments/assets/c4db5d69-d0fe-4509-9120-87e56e840e00" />


* Создано в free chat [Qwen](https://chat.qwen.ai/).
