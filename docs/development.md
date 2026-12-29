# Сборка · Development

[На главную](../README.ru.md) · [English](#english) · [Проверка в игре](testing.md)

## Русский

Для Windows нужны Python 3.13, Visual Studio 2022 с инструментами C++ x86, Windows SDK, Roslyn и .NET Framework 4.8. Команды выполняются из корня репозитория.

```powershell
python tests/run.py
```

Проверка собирает DLL, relay, локальный имитатор и временный менеджер без игровых файлов и распространяемой библиотеки Steam. Стенд выполняет код мода на моделях объектов UE3, проверяет панель, обмен двух гостей через loopback, лобби на четверых и экспорт журналов. Игра и Steam не запускаются.

### Один файл для игроков

Для локальной сборки укажите путь к официальной 32-битной библиотеке Steamworks.NET 2025.164.1 в переменной `FOC_STEAM_API`. Сборщик сверяет SHA-256. Сборщик включает эту библиотеку в менеджер. В исходниках Git нет бинарных файлов Steam и игры. Уведомление о лицензии Dear ImGui встроено в DLL.

```powershell
python tests/run.py --api "$env:FOC_STEAM_API"
Get-FileHash .\dist\FoCCoop-1.1.1.exe -Algorithm SHA256
```

Проверьте установку на изолированных копиях. Укажите копию TFOC.exe и каталог с тремя штатными меню. Дополнительный параметр `--previous` принимает корень управляемой установки 1.0.9, а `--baseline-manager` принимает проверенный менеджер 1.1.0. Уберите оба параметра для проверки чистой установки. Стенд работает во временном каталоге, проверяет повторную установку, удаление, повреждённые файлы и откат при ошибке. Игру он не запускает.

```powershell
python tests/test_manager.py .\dist\FoCCoop-1.1.1.exe "$env:FOC_TEST_EXE" "$env:FOC_TEST_MENUS" --previous "$env:FOC_TEST_PREVIOUS" --baseline-manager "$env:FOC_BASELINE_MANAGER"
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

### Single Windows manager

Set `FOC_STEAM_API` to a local copy of the official Steamworks.NET 2025.164.1 Windows x86 redistributable. The build verifies its SHA-256. The manager bundles the verified library. Keep Steam binaries, game files and installers out of Git. The proxy embeds the Dear ImGui license notice.

```powershell
python tests/run.py --api "$env:FOC_STEAM_API"
Get-FileHash .\dist\FoCCoop-1.1.1.exe -Algorithm SHA256
```

Supply a private copy of TFOC.exe and a directory with the three stock menus. The optional `--previous` argument points to a managed 1.0.9 fixture. The optional `--baseline-manager` argument points to the pinned 1.1.0 manager. Omit both for clean installation tests. The harness copies selected files into a temporary directory, tests repeat installation, removal, modified files and rollback on failure, and never executes the game.

```powershell
python tests/test_manager.py .\dist\FoCCoop-1.1.1.exe "$env:FOC_TEST_EXE" "$env:FOC_TEST_MENUS" --previous "$env:FOC_TEST_PREVIOUS" --baseline-manager "$env:FOC_BASELINE_MANAGER"
```

The release identity lives in [src/version.h](../src/version.h). The UE3 integration is in [src/proxy_dinput8](../src/proxy_dinput8/), networking in [relay](../relay/), the manager and local diagnostics in [installer](../installer/), and the build and UI compiler in [tools](../tools/). Start with [tests/run.py](../tests/run.py) for offline coverage.

The runner does not publish an artifact. [Live verification](testing.md#english) is a separate step.
