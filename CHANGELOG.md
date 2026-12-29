# FoC Co-op 1.1.2

[Русский](README.ru.md) · [English](README.md) · [Проверка / Verification](docs/testing.md)

## Русский

**Предварительный выпуск.** Установите один и тот же `FoCCoop-1.1.2.exe` на всех ПК. Закройте игру перед обновлением. Менеджер распознаёт проверенные установки 1.1.0, 1.1.1 и управляемую установку 1.0.9 с описью и резервными копиями.

- **Лобби.** В приглашении видно имя друга. При загрузке остаётся список игроков. Если за время между нажатием и обработкой команды изменились глава, приглашение или игрок в слоте, устаревшая команда отменяется.
- **Интерфейс.** Исправлены подсветка после смены фокуса, подписи на двух языках и подтверждение статистики. Меню реже обновляет неизменившиеся поля. Окна менеджера подстраиваются под доступное место. Можно прочитать длинную ошибку целиком и повторно сохранить архив.
- **Связь.** Исправлен конфликт записи и чтения быстрых команд. Готовность к загрузке проверяется по текущему составу отряда. Для временного отказа отправки добавлена повторная проверка в пределах текущей загрузки.
- **Кампания.** Исправлены повторный учёт одного персонажа, перенос таймера между игроками, восстановление камеры и обработка смены объектов при загрузке. Неоднозначные цели отмечаются в журнале.
- **Диагностика.** Инвентарь проверяется раньше в начале The Exodus. В парном отчёте видно состояние цели и маркеров после обработки снимка на ПК гостя. Отчёт различает недоступные и пустые данные.

**Нужна проверка на двух ПК.** В The Exodus повторите **Restart Level** у обучения инверсии и **Restart Checkpoint** до и после подбора предохранителя. Вылет хоста и исчезновение предмета остаются открытыми. Сохраните два ZIP до нового запуска и передавайте их приватно.

## English

**Pre-release.** Use the same `FoCCoop-1.1.2.exe` on every PC. Close the game before updating. The manager recognizes verified 1.1.0 and 1.1.1 installations and a managed 1.0.9 installation with its manifest and backups.

- **Lobby.** Invitations show the sender. The squad stays visible while loading. An action is cancelled if the chapter, invitation or player it targeted changed after the click.
- **Interface.** Fixed stale highlights, RU/EN captions and stats consent. The panel updates unchanged fields less often. Manager windows adapt to the available screen space. You can read long errors in full and save the archive again.
- **Connection.** Fixed a conflict between reading and writing quick commands. The load check uses the current roster. A temporary send failure can be retried within the same load.
- **Campaign.** Fixed duplicate character counts, timers carrying over between players, camera recovery and handling of replaced objects during loading. Ambiguous targets are reported in the logs.
- **Diagnostics.** Inventory checks start earlier in The Exodus. The paired report shows objective and marker state after the guest processes a snapshot. It distinguishes missing evidence from empty data.

**Two-PC testing needed.** In The Exodus, try **Restart Level** at the inversion tutorial and **Restart Checkpoint** before and after picking up the fuse. The host crash and missing item remain open. Save both ZIPs before relaunching and share them privately.
