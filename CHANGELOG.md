# FoC Co-op 1.1.1

[Русский](README.ru.md) · [English](README.md) · [Проверка / Verification](docs/testing.md)

## Русский

**Предварительный выпуск.** У всех участников должен быть один и тот же `FoCCoop-1.1.1.exe`. Один менеджер устанавливает, проверяет и удаляет мод, а также сохраняет диагностические журналы.

- **Перезапуски.** Добавлена проверка диалога обучения на хосте. При смене мира или соединения мод заново проверяет готовность игроков. Действия от предыдущей загрузки не должны попадать в следующую сцену.
- **Сеть.** Новые пакеты координат и визуальных событий привязаны к загрузке. Для неподвижного персонажа частота отчётов снижена с 8 до 4 в секунду. При кратком отказе отправки relay повторяет доставку визуальных событий по порядку в пределах 250 мс.
- **Камера и движение.** Исправлены возврат камеры после ролика, перенос таймеров между персонажами и повторные попытки перемещения при смене соединения.
- **HUD и лобби.** Уточнены выбор главы, отображение готовности и длинных имён. Мод сохраняет локальные цели при совпадении номеров и ищет объекты для всей группы меток за один проход.
- **Диагностика.** Добавлены наблюдения за сюжетным предохранителем. Экспорт выполняется в фоне. Сравнение двух журналов отмечает неполные данные и несовпадающие сеансы.

На локальных стендах проверены установка, обновление, откат при сбое, игровые сценарии с имитацией объектов UE3 и обмен через имитатор relay. В *The Exodus* нужны два ПК для проверки вылета хоста после **Restart Level** и предохранителя после **Restart Checkpoint**.

## English

**Pre-release.** Use the same `FoCCoop-1.1.1.exe` on every PC. One manager installs, repairs and removes the mod and saves diagnostic logs.

- **Restarts.** The host checks that the tutorial dialog exists. A world or connection change renews readiness checks. The guest processes the new load before applying queued effects.
- **Networking.** Position and visual updates carry load identifiers. Stationary players send four reports per second, down from eight. The relay retries briefly blocked visual events in order for up to 250 ms.
- **Camera and movement.** Fixed camera restoration after a cutscene, timers carrying over to replacement players, and repeated movement attempts during a reconnect.
- **HUD and lobby.** Improved chapter selection, readiness display and long names. Local objectives survive ID collisions. A single object scan resolves a batch of marker targets.
- **Diagnostics.** Added story fuse observations and background log export. Paired reports flag incomplete data and conflicting sessions.

Offline checks cover installation, upgrade, rollback on failure, simulated UE3 objects and mock relay traffic. The host crash after **Restart Level** and the fuse after **Restart Checkpoint** still need a two-PC run in *The Exodus*.
