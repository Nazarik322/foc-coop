# Черновик release notes / Draft release notes

## Русский

- Добавлена обработка вылета хоста, если обучение инверсии пытается открыть диалог через отсутствующий объект у гостя.
- Добавлены записи о сюжетном предохранителе, инвентаре, боксе и сценарии выдачи в The Exodus.
- При совпадении имён визуальных событий в двух загруженных участках гость откладывает применение до однозначного результата.
- Restart-Fuse Test 2 включает все три изменения. Установка, обновление с Test 1 и откат прошли офлайн-проверки. Парный прогон рестартов, дверей и сюжетных сцен остаётся открытым.
- В ветке для проверки исходников добавлены локальный анализ двух журналов, исправления сбора диагностических записей, обновление исходной разметки Co-op и пропуск повторного копирования уже обработанного сетевого снимка. Разметка и оптимизация прошли локальные проверки и пока не вошли в Test 1 или Test 2. Живых замеров FPS и пинга пока нет.

## English

- Added a guard for the host crash when the look inversion tutorial tries to open a dialog through a missing guest object.
- Added logging for the story fuse, player inventories, fuse box and grant sequence in The Exodus.
- When two loaded areas contain the same visual event label, the guest waits for an unambiguous match.
- Restart-Fuse Test 2 includes all three changes. Install, upgrade from Test 1, and rollback passed offline checks. Two-PC verification of restarts, doors and story scenes is pending.
- The source review branch adds offline log pairing, fixes the diagnostic export, updates the Co-op panel source, and skips repeat copies of an already processed snapshot. The panel and network changes passed local checks and are pending packaging. Test 1 and Test 2 remain the existing playtest builds. Live frame rate and latency have yet to be measured.
