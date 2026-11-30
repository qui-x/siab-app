"""Mapeamento contra o JSON REAL do notebook (data_sample.json): trava as correcoes de GPU Intel integrada, temperatura do
SSD, nucleos P/E sem colisao e capacidade total da bateria. python tests/test_lhm_real.py"""
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from agent.collectors import lhm_tree                 # noqa: E402
from agent.collectors.lhm import build_readings       # noqa: E402


def load():
    raw = (ROOT / "data_sample.json").read_bytes()
    return {r.key: r for r in build_readings(lhm_tree.to_rows(lhm_tree.parse_tree(raw).sensors), "t")}


def test_real_mapping():
    d = load()
    v = lambda k: d[k].value                                                        # noqa: E731
    assert v("cpu.package_temp_c") == 44.0 and "cpu.core_max_temp_c" in d
    assert "cpu.core_temp_c.p1" in d and "cpu.core_temp_c.e8" in d                   # P e E nao colidem
    assert "cpu.clock_mhz" in d and v("cpu.clock_mhz") > 0
    assert "gpu.lhm.util_pct" in d and "gpu.clock_mhz" in d and "gpu.power_w" in d   # GPU Intel integrada
    assert v("ssd.temp_c") == 49.0 and v("ssd.temp_sensor1_c") == 68.9               # Composite x Temperature #1
    assert v("battery.lhm.design_mwh") == 58003.0 and v("battery.lhm.full_mwh") == 40310.0
    assert abs(v("battery.lhm.wear_pct") - 30.5) < 0.1
    assert abs(v("ram.lhm.used_gb") - 11.6) < 0.05                                   # RAM fisica
    assert not [k for k in d if "%5C" in k or len(k) > 90], "chave com id URL-encoded/enorme"
    assert not [k for k in d if k.startswith("cpu.core_") and "#" in k], "colisao de chave entre nucleos"
    n = sum(not k.startswith("lhm.") for k in d)
    assert n >= 40, n
    print(f"OK    test_real_mapping ({n} de {len(d)} leituras com chave canonica)")


if __name__ == "__main__":
    test_real_mapping()
