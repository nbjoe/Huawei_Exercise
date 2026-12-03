import tomllib
from pathlib import Path

import pytest

from scripts.install_mcp import VERSION, updated_config, write_config


def test_installer_adds_configuration_and_keeps_other_servers():
    original = '[mcp_servers.other]\ncommand = "other.exe"\n'
    destination = Path(r"C:\Test Files\用户\HuaweiExerciseMCP") / VERSION

    updated = updated_config(original, destination)
    servers = tomllib.loads(updated)["mcp_servers"]

    assert servers["other"] == {"command": "other.exe"}
    assert servers["huawei-exercise"]["cwd"] == str(destination)
    assert updated_config(updated, destination) == updated


def test_installer_preserves_settings_when_replacing_its_own_configuration():
    original = updated_config('', Path('previous-release'))
    original += '\n[mcp_servers.other]\ncommand = "other.exe"\n'

    updated = updated_config(original, Path('next-release'))
    servers = tomllib.loads(updated)["mcp_servers"]

    assert servers["huawei-exercise"]["cwd"] == 'next-release'
    assert servers["other"]["command"] == 'other.exe'


def test_installer_does_not_overwrite_manual_configuration():
    original = '[mcp_servers.huawei-exercise]\ncommand = "custom.exe"\n'

    with pytest.raises(ValueError, match='manually configured'):
        updated_config(original, Path('release'))


def test_config_write_detects_changes_during_installation(tmp_path):
    config = tmp_path / 'config.toml'
    config.write_text('model = "new"\n', encoding='utf-8')

    with pytest.raises(RuntimeError, match='changed during installation'):
        write_config(config, '', updated_config('', Path('release')))

    assert config.read_text(encoding='utf-8') == 'model = "new"\n'
