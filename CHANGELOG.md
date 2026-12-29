# FoC Co-op 1.1.0

[Русский](README.ru.md) · [English](README.md) · [Проверка / Verification](docs/testing.md)

## Русский

Один менеджер для установки, ремонта, удаления и диагностики. Номер версии виден в меню, окне менеджера и игровых журналах.

- **Перезапуски.** Добавлена защита от обращения к отсутствующему диалогу обучения на хосте. Новый цикл загрузки сбрасывает готовность. Замена локального контроллера и повторный ID игрока больше не дают преждевременно запустить миссию.
- **Мир и HUD.** Мод отслеживает владельца паузы и своих маркеров. Совпадающие имена объектов после подгрузки проверяются повторно. Локальные маркеры сохраняются при совпадении номеров.
- **Кооператив.** Обновлены расположение кнопок, подтверждение выбора главы, отображение сложности, фокус и длинные имена на кириллице.
- **Сеть.** Гость пропускает повторное копирование неизменившегося снимка. Статистика прежней загрузки не подменяет подтверждение новой.
- **Kismet.** При замене объекта мод заново считывает начальный счётчик. Перестановка объектов GameInfo при подгрузке сохраняет историю активаций.
- **Диагностика.** Экспорт включает локальные замеры гостя и события предохранителя. Если оба игрока включили статистику, случайная метка связывает два журнала одного прогона.

Проверено локально, в том числе обновление с 1.0.9 и восстановление меню. Предохранитель после рестарта остаётся открытой проблемой. Проверки в игре, замеры FPS и задержки через Steam впереди.

## English

One manager installs, repairs and removes the mod and exports diagnostics. The menu, manager and gameplay log share one version number.

- **Restarts.** Guarded the missing tutorial dialog on the host. A new load resets readiness. Replaced local controllers and duplicate player IDs can no longer release the load early.
- **World and HUD.** The mod tracks ownership of pauses and mirrored markers, rechecks duplicate labels after streaming and keeps native markers when IDs collide.
- **Co-op.** Revised the button layout, chapter confirmation, difficulty labels, focus feedback and long Cyrillic names.
- **Network.** Guests skip repeat copies of unchanged snapshots. Progress from a previous load cannot replace a new load acknowledgement.
- **Kismet.** The mod reads a fresh activation counter for a replacement object and keeps tracking active operations when GameInfo objects change order during streaming.
- **Diagnostics.** Exports include local guest samples and fuse events. When both players enable stats, a random label links their logs for comparison.

Offline checks include upgrading from 1.0.9 and restoring the original menu. The missing fuse remains open. In-game verification, frame rate and Steam latency measurements are pending.
