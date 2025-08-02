from aws_proxy import utils


class TestCore:
    def test_core_functionality(self, tmp_path, monkeypatch):
        # Test save_state and remove_state
        from aws_proxy import core

        test_id = "i-test123"
        test_region = "us-east-1"
        test_ip = "1.2.3.4"
        # Patch STATE_PATH to temp file
        monkeypatch.setattr(core, "STATE_PATH", tmp_path / "state.json")
        core.save_state(test_id, test_region, test_ip)
        # Check file written
        import json

        with open(tmp_path / "state.json") as f:
            state = json.load(f)
        assert test_id in state
        assert state[test_id]["region"] == test_region
        assert state[test_id]["public_ip"] == test_ip
        # Remove state
        core.remove_state(test_id)
        with open(tmp_path / "state.json") as f:
            state = json.load(f)
        assert test_id not in state


class TestConfig:
    def test_config_loading(self, tmp_path, monkeypatch):
        # Test config load/save
        from aws_proxy import config

        test_cfg = config.Config(
            default_region="eu-west-1",
            default_key_name="testkey",
            default_key_path=str(tmp_path / "testkey.pem"),
        )
        # Patch CONFIG_PATH/CONFIG_DIR
        monkeypatch.setattr(config, "CONFIG_DIR", tmp_path)
        monkeypatch.setattr(config, "CONFIG_PATH", tmp_path / "config.yaml")
        config.save(test_cfg)
        loaded = config.load()
        assert loaded.default_region == "eu-west-1"
        assert loaded.default_key_name == "testkey"
        assert loaded.default_key_path == str(tmp_path / "testkey.pem")
        # Test default config if file missing
        (tmp_path / "config.yaml").unlink()
        loaded2 = config.load()
        assert loaded2.default_region == "us-east-1"
        assert loaded2.default_key_name is None
        assert loaded2.default_key_path is None


class TestUtils:
    def test_utils_function(self, monkeypatch):
        class MockResponse:
            def __init__(self, text):
                self.text = text

            def raise_for_status(self):
                pass

        monkeypatch.setattr(
            "requests.get", lambda url, timeout: MockResponse("8.8.8.8")
        )
        ip = utils.get_public_ip()
        assert ip == "8.8.8.8"
