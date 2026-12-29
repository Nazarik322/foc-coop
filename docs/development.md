# Сборка · Development

[На главную](../README.ru.md) · [English](#english) · [Проверка в игре](testing.md)

## Русский

Для Windows нужны Python 3.13, Visual Studio 2022 с инструментами C++ x86, Windows SDK, Roslyn и .NET Framework 4.8. Команды выполняются из корня репозитория.

```powershell
python tests/run.py
```

Проверка собирает DLL, relay, локальный имитатор и временный менеджер без игровых файлов и распространяемой библиотеки Steam. Стенд выполняет код мода на моделях объектов UE3, проверяет панель, обмен двух гостей через loopback, лобби на четверых и экспорт журналов. Игра и Steam не запускаются.

В 21 группу входят тесты скомпилированных команд панели на русском и английском языках, конфликтов чтения и записи команд, повторного подключения и отложенного применения цели. Счётчики инструкций относятся к тестовой машине AVM1. Для оценки частоты кадров, ввода, шрифта и расположения относительно штатного меню нужен запуск игры.

### Один файл для игроков

Для локальной сборки укажите путь к официальной 32-битной библиотеке Steamworks.NET 2025.164.1 в переменной `FOC_STEAM_API`. Сборщик проверяет SHA-256 и включает библиотеку в менеджер. В исходниках Git нет бинарных файлов Steam и игры. Уведомление о лицензии Dear ImGui встроено в DLL.

```powershell
python tests/run.py --api "$env:FOC_STEAM_API"
Get-FileHash .\dist\FoCCoop-1.1.2.exe -Algorithm SHA256
```

Для чистой установки достаточно копии TFOC.exe и каталога с тремя исходными меню. Дополнительные параметры включают проверки обновления. `--previous` указывает на копию управляемой установки 1.0.9, `--baseline-manager` на проверенный менеджер 1.1.0, `--previous-manager` на проверенный менеджер 1.1.1. Стенд работает во временном каталоге, проверяет повторную установку, удаление, повреждённые файлы и откат при ошибке. Игру он не запускает.

```powershell
python tests/test_manager.py .\dist\FoCCoop-1.1.2.exe "$env:FOC_TEST_EXE" "$env:FOC_TEST_MENUS" --previous "$env:FOC_TEST_PREVIOUS" --baseline-manager "$env:FOC_BASELINE_MANAGER" --previous-manager "$env:FOC_PREVIOUS_MANAGER"
```

### Структура

| Путь | Назначение |
| --- | --- |
| [src/version.h](../src/version.h) | Единый номер для DLL, relay, менеджера, панели и диагностики |
| [src/proxy_dinput8](../src/proxy_dinput8/) | Игровой поток, состояние кампании, загрузка, маркеры и транспорт |
| [relay](../relay/) | Связь между игроками и имитатор для локальных тестов |
| [installer](../installer/) | Установка с откатом, разметка меню и сбор журналов |
| [tools](../tools/) | Сборка, компилятор панели и сравнение журналов |
| [tests](../tests/) | Автономные проверки и отдельная проверка менеджера |

## English

Use Windows, Python 3.13, Visual Studio 2022 with the x86 C++ toolchain, Windows SDK, Roslyn and .NET Framework 4.8. Run commands from the repository root.

```powershell
python tests/run.py
```

This builds the proxy, relay, local mock and a temporary manager without a Steam redistributable or game files. It exercises mod code with simulated UE3 objects, panel commands, two loopback guests, a four-member mock lobby and diagnostic exports. No live Steam connection or game launch is required.

The 21 suites cover compiled RU/EN panel commands, simultaneous command readers and writers, reconnection and delayed objective updates. Instruction counts belong to the AVM1 test interpreter. Check frame rate, input, fonts and placement against the stock menu in the game.

### Single Windows manager

Set `FOC_STEAM_API` to a local copy of the official Steamworks.NET 2025.164.1 Windows x86 redistributable. The build verifies its SHA-256. The manager bundles the verified library. Keep Steam binaries, game files and installers out of Git. The proxy embeds the Dear ImGui license notice.

```powershell
python tests/run.py --api "$env:FOC_STEAM_API"
Get-FileHash .\dist\FoCCoop-1.1.2.exe -Algorithm SHA256
```

For clean installation tests, supply a private copy of TFOC.exe and a directory with the three stock menus. Add `--previous` for a managed 1.0.9 fixture, `--baseline-manager` for the pinned 1.1.0 manager and `--previous-manager` for the pinned 1.1.1 manager. The harness tests repeat installation, removal, modified files and rollback on failure in a temporary directory. It never executes the game.

```powershell
python tests/test_manager.py .\dist\FoCCoop-1.1.2.exe "$env:FOC_TEST_EXE" "$env:FOC_TEST_MENUS" --previous "$env:FOC_TEST_PREVIOUS" --baseline-manager "$env:FOC_BASELINE_MANAGER" --previous-manager "$env:FOC_PREVIOUS_MANAGER"
```

The release identity lives in [src/version.h](../src/version.h). The UE3 integration is in [src/proxy_dinput8](../src/proxy_dinput8/), networking in [relay](../relay/), the manager and local diagnostics in [installer](../installer/), and the build and UI compiler in [tools](../tools/). Start with [tests/run.py](../tests/run.py) for offline coverage.

The runner does not publish an artifact. [Live verification](testing.md#english) is a separate step.
