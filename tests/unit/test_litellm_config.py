from pathlib import Path

import yaml


def test_proxy_config_maps_xah_text_and_image_models() -> None:
    config_path = Path(__file__).parents[2] / "config" / "litellm_config.yaml"

    with config_path.open(encoding="utf-8") as config_file:
        config = yaml.safe_load(config_file)

    models = {
        entry["model_name"]: entry["litellm_params"] for entry in config["model_list"]
    }
    assert models == {
        "content-text": {
            "model": "openai/deepseek-v4.1-flash",
            "api_base": "https://api.xah.io/v1",
            "api_key": "os.environ/XAH_API_KEY",
        },
        "content-image": {
            "model": "openai/daongocson12022004/gpt-image-2",
            "api_base": "https://api.xah.io/v1",
            "api_key": "os.environ/XAH_API_KEY",
        },
    }
    assert config["general_settings"] == {
        "master_key": "os.environ/LITELLM_PROXY_API_KEY"
    }
