# Сборка · Development

[На главную](../README.ru.md) · [English](#english) · [Проверка в игре](testing.md)

## Русский

Для Windows нужны Python 3.13, Visual Studio 2022 с инструментами C++ x86, Windows SDK, Roslyn и .NET Framework 4.8. Команды выполняются из корня репозитория.

```powershell
python tests/run.py
```

Проверка собирает DLL, relay, локальный имитатор и временный менеджер без игровых файлов и распространяемой библиотеки Steam. Стенд выполняет код мода на моделях объектов UE3, проверяет панель, обмен двух гостей через loopback, лобби на четверых и экспорт журналов. Игра и Steam не запускаются.

### Один файл для игроков

Для локальной сборки укажите путь к официальной 32-битной библиотеке Steamworks.NET 2025.164.1 в переменной `FOC_STEAM_API`. Сборщик сверяет SHA-256. Библиотека и установщик остаются вне Git.

```powershell
python tests/run.py --api "$env:FOC_STEAM_API"
Get-FileHash .\dist\FoCCoop-1.1.0.exe -Algorithm SHA256
```

Перед передачей проверьте результат на собственных изолированных копиях. Укажите в переменных путь к копии TFOC.exe, каталог с тремя исходными файлами меню и корень тестовой установки 1.0.9. Проверка копирует нужные файлы во временный каталог, сверяет установку и откат, повреждённые файлы и повторное обновление. Уберите параметр `--previous`, если проверяете только чистую установку.

```powershell
python tests/test_manager.py .\dist\FoCCoop-1.1.0.exe "$env:FOC_TEST_EXE" "$env:FOC_TEST_MENUS" --previous "$env:FOC_TEST_PREVIOUS"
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

Set `FOC_STEAM_API` to a local copy of the official Steamworks.NET 2025.164.1 Windows x86 redistributable. The build verifies its SHA-256. Keep dependencies and installers out of Git.

```powershell
python tests/run.py --api "$env:FOC_STEAM_API"
Get-FileHash .\dist\FoCCoop-1.1.0.exe -Algorithm SHA256
```

For installation checks, supply a private copy of TFOC.exe, a directory with the three stock menus and the root of a managed 1.0.9 fixture. The harness copies selected files to a temporary directory, tests upgrade, repair, rollback and unknown files, and never executes the game. Omit `--previous` for clean-install checks alone.

```powershell
python tests/test_manager.py .\dist\FoCCoop-1.1.0.exe "$env:FOC_TEST_EXE" "$env:FOC_TEST_MENUS" --previous "$env:FOC_TEST_PREVIOUS"
```

The release identity lives in [src/version.h](../src/version.h). The UE3 integration is in [src/proxy_dinput8](../src/proxy_dinput8/), networking in [relay](../relay/), the manager and local diagnostics in [installer](../installer/), and the build and UI compiler in [tools](../tools/). Start with [tests/run.py](../tests/run.py) for offline coverage.

The runner does not publish an artifact. [Live verification](testing.md#english) is a separate step.
