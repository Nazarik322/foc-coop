# Проверка в игре · Playtest guide

[На главную](../README.ru.md) · [English](#english) · [Изменения](../CHANGELOG.md)

## Русский

На оба ПК поставьте один и тот же `FoCCoop-1.1.2.exe`. Сверьте SHA-256 и номер в меню. Используйте отдельное тестовое сохранение. До запуска откройте **Диагностику** в менеджере на каждом ПК. Обмен статистикой с хостом включайте только по согласию.

На обоих ПК выполните команду в каталоге загрузки и сравните результат с файлом SHA-256 из [выпуска 1.1.2](https://github.com/Nazarik322/foc-coop/releases/tag/coop-v1.1.2).

```powershell
Get-FileHash .\FoCCoop-1.1.2.exe -Algorithm SHA256
```

### Первый прогон на двух ПК

1. **The Exodus.** Хост приглашает гостя. Выберите главу и сложность, подтвердите готовность и начните миссию. Оба игрока должны получить управление после загрузки.
2. **Restart Level.** Дойдите до обучения инверсии, перезапустите уровень через паузу и снова пройдите обучение. Проверьте, что хост остался в игре, у гостя есть HUD и управление, а цель продвигается.
3. **Restart Checkpoint.** На отдельных попытках перезапустите контрольную точку до подбора предохранителя и после подбора, но до установки. Запишите, кто его взял, видят ли предмет оба игрока, можно ли вставить его в бокс и обновилась ли цель. Повторите с другим носителем. Если проход блокируется, сохраните журналы сразу.
4. **Шлюз.** Пройдите в обоих порядках. Повторите с задержкой гостя и активацией двери гостем. Проверьте положение, анимацию, камеру, возможность продолжить путь после падения.
5. **Переподключение.** Выйдите гостем и повторите приглашение. Проверьте готовность, сброс при смене главы, отсутствие ложных маркеров и возврат из неудачной загрузки. Убедитесь, что после повторного входа оба игрока видят движение друг друга, а после ролика каждый управляет своей камерой.

После парного прогона повторите подходящие сценарии в каждой доступной главе, затем втроём и вчетвером. Отдельно проверьте HP, смерть и возрождение, оружие, обычные и тяжёлые патроны, трансформацию, ролики и System Failure. Записывайте результаты отдельно по главам.

Проверьте панель на русском и английском при 1280×720, 1920×1080 и 2560×1440. Попробуйте длинное имя на кириллице, смену фокуса, выбор и отмену главы, приглашение, исключение, готовность и её отмену. Сверьте текст обеих меток версии и видимость штатного меню вне кооператива.

На экране приглашения сверьте имя отправителя. После смены главы проверьте, что предыдущая готовность сброшена. Убедитесь, что после выхода игрока его имя и задержка исчезают со строки, а новый участник не наследует запрос исключения. На экране загрузки должен остаться состав отряда. После отключения статистики для её повторного включения снова требуется подтверждение.

### Что сохранить

На каждом ПК закройте игру и дождитесь ZIP на рабочем столе или нажмите **Сохранить журналы в ZIP** до нового запуска. Приложите два архива приватно. Укажите роль каждого, SHA-256, главу, точку, действие, время с часовым поясом, ожидаемый и наблюдаемый результат. При вылете сохраните соответствующий дамп отдельно. Не публикуйте исходные журналы и дампы в открытых задачах.

### Сравнение журналов

```powershell
python tools/pair_logs.py host.zip guest.zip --limit 20
```

Утилита читает указанные ZIP или журналы локально и выводит JSON. Когда оба игрока включили статистику, хост передаёт гостю случайную метку прогона. Она остаётся в `team.log`. В отчёт не попадают сама метка и локальные номера процессов. Без метки совпадения считаются предварительными. Часы двух ПК не сравниваются.

Менеджер отбирает строки известных форматов. Вместо названия оружия в ZIP остаётся его состояние (`present`, `none` или `unknown`). Для проверки предохранителя используйте отдельное поле `carried`. Метка прогона в `team.log` нужна для сравнения двух ПК. Перед отправкой проверьте содержимое архива.

Для длинных журналов менеджер сохраняет заголовок и последние 12 МиБ, пропуская незавершённую строку. Сначала смотрите `warnings`. Метка `collector_limit_reached` означает, что части истории может не быть. Предел входных данных на один ПК составляет 16 МиБ для выбранных файлов после распаковки. Параметр `--limit` от 0 до 200 меняет число примеров. Итоговые счётчики учитывают все прочитанные события.

| Поле отчёта | Что оно означает |
| --- | --- |
| `confirmed_key` | Совпали версия, прогон, миссия, загрузка и хотя бы один номер снимка. Различия полей указаны отдельно |
| `candidate_key` / `no_shared_sequence` | Привязка неполная или у журналов нет общих номеров снимков |
| `blocked` / `mission_conflict` | Данные о прогоне или карте противоречат друг другу |
| `same_map_game_replaced` | На той же карте сменился объект GameInfo. Для определения команды рестарта нужна запись игрока |
| `guest_hud_apply` | Наблюдения на ПК гостя после обработки снимка. Сравните ожидаемую и фактическую цель, число отложенных и неоднозначных меток |
| `watch` / `at_limit` | Номер операции Kismet действует только на своём ПК. При достижении лимита часть операций могла остаться вне наблюдения |

`seq=0` в журнале означает отсутствие свежего снимка, а `carried=-1` — неизвестное состояние инвентаря. В строке `hud_apply` значение `obj=-2` означает, что текущую цель прочитать не удалось. Значение `-1` у счётчика меток означает нехватку данных. Поля HUD не показывают, что именно увидел игрок. Для этого сохраните снимок экрана. Пропуски записей сами по себе не доказывают потерю пакетов или исчезновение предмета.

## English

Use the same `FoCCoop-1.1.2.exe` on both PCs. Compare SHA-256 and the menu version. Use a separate test save. Open **Diagnostics** on each PC before launching. Only enable sharing with the host if everyone agrees.

Run this command in the download folder on both PCs and compare the results with the SHA-256 file from the [1.1.2 release](https://github.com/Nazarik322/foc-coop/releases/tag/coop-v1.1.2).

```powershell
Get-FileHash .\FoCCoop-1.1.2.exe -Algorithm SHA256
```

### First two-PC run

1. **The Exodus.** Invite the guest, pick the chapter and difficulty, confirm readiness and start. Check that both players gain control after loading.
2. **Restart Level.** Reach the look inversion tutorial, restart the level from pause and play through the tutorial again. Verify host survival, guest HUD and input, and objective progression.
3. **Restart Checkpoint.** Restart in separate attempts before picking up the fuse and after pickup but before insertion. Record the carrier, item visibility on both PCs, whether insertion works and whether the objective advances. Swap carriers. Save logs immediately if blocked.
4. **Airlock.** Try both crossing orders, a delayed guest and guest activation. Check position, animation, camera and recovery after a fall.
5. **Reconnect.** Leave as the guest and invite again. Check readiness, reset after a chapter change, marker ownership and recovery from a failed load. Verify that both players still see each other move after rejoining and that each camera returns to its owner after a cutscene.

Repeat applicable checks in each available chapter and then with three and four players. Record HP, death and revival, weapons, standard and heavy ammo, transformation, cutscenes and System Failure per chapter.

Check both languages at 1280×720, 1920×1080 and 2560×1440. Exercise long Cyrillic names, focus, selection, cancel, invite, removal, ready and unready. Verify both version labels and the original menus outside Co-op.

Check the sender on the invitation screen. Changing chapter should clear previous votes. When a player leaves, their name and latency should disappear. A replacement must not inherit a kick confirmation. The roster should remain visible while loading. After stopping stats, turning them back on requires fresh consent.

### Evidence and comparison

Wait for the desktop ZIP after closing the game or use **Save logs as ZIP** before relaunching. Share both archives privately. Include roles, SHA-256, chapter, checkpoint, action, local time with zone, expected and actual results. Keep matching crash dumps separate. Keep raw logs and dumps out of public issues.

```powershell
python tools/pair_logs.py host.zip guest.zip --limit 20
```

The tool reads the supplied ZIPs or logs locally and prints JSON. When both players enable stats, the host sends the guest a random run label. It stays in `team.log`. The report omits the label and local process IDs. Without a shared label the tool shows candidate matches only. It never aligns the two PC clocks.

The manager exports recognized record formats. The ZIP records weapon state as `present`, `none` or `unknown`. Use the separate `carried` field for the story fuse. The run label in `team.log` links the two PCs. Review each archive before sharing.

For long logs, the manager keeps the header and the last 12 MiB and skips unfinished lines. Check `warnings` first. The `collector_limit_reached` warning means some history may be missing. The analyzer accepts up to 16 MiB of selected uncompressed files per PC. Set `--limit` from 0 to 200 to control examples. Counts cover all events read.

| Report field | Meaning |
| --- | --- |
| `confirmed_key` | Same build, run, mission, load epoch and at least one snapshot sequence. The report lists any field differences separately |
| `candidate_key` / `no_shared_sequence` | Evidence is incomplete or there are no common sequence numbers |
| `blocked` / `mission_conflict` | Run or map evidence conflicts |
| `same_map_game_replaced` | GameInfo changed on the same map. Use the player's notes to identify the restart command |
| `guest_hud_apply` | Guest observations after processing a snapshot. Compare the expected and current objectives and check pending or ambiguous markers |
| `watch` / `at_limit` | A Kismet watch number is local to one PC. Once the limit is reached, observations may be incomplete |

In the log, `seq=0` means there is no fresh snapshot and `carried=-1` means inventory state is unknown. In a `hud_apply` row, `obj=-2` means the current objective could not be read. A marker count of `-1` means there was insufficient data. Save a screenshot to show what was actually visible. Gaps alone cannot establish packet loss or a missing item.
