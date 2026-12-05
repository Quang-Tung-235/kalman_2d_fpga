"""Validate project sources and regenerate path assignments under mock Quartus Tcl."""
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import tempfile


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
UART = Path("kalman_2d_fpga/quartus")
JTAG = Path("jtag_board_test/quartus")
DEVICE = "EP4CGX150DF31C7"
CORE_PATHS = {path.relative_to(ROOT) for path in (ROOT / "kalman_2d_fpga/rtl/core").glob("*.v")}
TOPS = {
    "kalman_de2i_150": (UART, "kalman_top", CORE_PATHS
                        | {path.relative_to(ROOT) for path in (ROOT / "kalman_2d_fpga/rtl/comm").glob("*.v")}
                        | {Path("kalman_2d_fpga/rtl/top/kalman_top.v")}),
    "io_test": (JTAG / "io_test", "board_io_test_top",
                {Path("jtag_board_test/rtl") / name for name in ("hex7seg.v", "board_io_test_top.v")}),
    "kf_jtag": (JTAG / "kf_jtag", "kf_jtag_top", CORE_PATHS
                | {Path("jtag_board_test/rtl") / name for name in ("hex7seg.v", "kf_jtag_top.v")}),
}


def assignments(path):
    return [shlex.split(line) for line in path.read_text().splitlines()
            if line.startswith("set_global_assignment -name ")]


def run(command, cwd, *, capture=False):
    print(f"$ (cd {cwd} && {shlex.join(str(part) for part in command)})", flush=True)
    result = subprocess.run(command, cwd=cwd, check=True, text=True,
                            stdout=subprocess.PIPE if capture else None)
    return result.stdout


def main():
    with tempfile.TemporaryDirectory() as temporary:
        scratch = Path(temporary)
        for name, (folder, top, expected) in TOPS.items():
            local = scratch / folder
            local.mkdir(parents=True, exist_ok=True)
            qsf = ROOT / folder / (name + ".qsf")
            for suffix in (".qsf", ".qpf"):
                shutil.copy(ROOT / folder / (name + suffix), local)
            declared = assignments(qsf)
            files = set()
            assert any(row[2:4] == ["TOP_LEVEL_ENTITY", top] for row in declared)
            assert any(row[2:4] == ["DEVICE", DEVICE] for row in declared)
            assert f'PROJECT_REVISION = "{name}"' in (ROOT / folder / (name + ".qpf")).read_text()
            raw_sources = [row[3] for row in declared if row[2] == "VERILOG_FILE"]
            assert len(raw_sources) == len(expected)
            for src in raw_sources:
                dated = re.fullmatch(r"F:/kalman_2d_fpga/(.+)", src)
                if dated:
                    print(f"STALE outside original drive {folder / qsf.name} -> {src}")
                resolved = (ROOT / dated[1] if dated else ROOT / folder / src).resolve()
                assert resolved.is_file()
                files.add(resolved.relative_to(ROOT))
            assert files == expected, name

            traces_sdc = []
            for _, _, kind, value, *_ in declared:
                if kind == "SDC_FILE":
                    resolved = (ROOT / folder / value).resolve()
                    assert resolved.is_file()
                    traces_sdc.append(resolved)
            assert len(traces_sdc) == 1, name
            sdc = traces_sdc[0]
            target = scratch / sdc.relative_to(ROOT)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(sdc, target)
            assert "create_clock -name CLOCK_50 -period 20.000" in sdc.read_text()
            for src in expected:
                local_src = scratch / src
                local_src.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(ROOT / src, local_src)

        for folder, entry in ((UART, "create_project.tcl"), (JTAG, "create_projects.tcl")):
            extras = [entry] if folder == UART else [entry, "de2i150_pins.tcl"]
            for filename in extras:
                shutil.copy(ROOT / folder / filename, scratch / folder)
            trace = run(["tclsh", HERE / "trace-project.tcl", entry], scratch / folder, capture=True)
            print(trace, end="", flush=True)
            configs, emitted, constraints = {}, {}, {}
            for line in trace.splitlines():
                if line.startswith("CONFIG\t"):
                    _, name, top, device = line.split("\t")
                    configs[name] = (top, device)
                elif line.startswith("RTL\t"):
                    _, name, source = line.split("\t")
                    emitted.setdefault(name, []).append(Path(source).relative_to(scratch))
                elif line.startswith("SDC\t"):
                    _, name, sdc = line.split("\t")
                    assert Path(sdc).is_file()
                    constraints[name] = Path(sdc).name
            expected_names = {"kalman_de2i_150"} if folder == UART else {"io_test", "kf_jtag"}
            assert configs.keys() == emitted.keys() == constraints.keys() == expected_names
            for name in configs:
                location, top, expected = TOPS[name]
                assert configs[name] == (top, DEVICE)
                assert set(emitted[name]) == expected and len(emitted[name]) == len(expected)
                sources = [scratch / path for path in emitted[name]]
                if name != "kalman_de2i_150":
                    sources.append(ROOT / "jtag_board_test/sim/altsource_probe_stub.v")
                run(["iverilog", "-g2001", "-Wall", "-tnull", "-s", top, *sources], scratch / location)
                print(f"PASS {name} regenerated source list and Verilog-2001 elaboration ({len(emitted[name])} files)")

    for name, width in (("rom_meas.hex", 21), ("rom_exp.hex", 32)):
        rom = ROOT / JTAG / "kf_jtag" / name
        rows = rom.read_text().splitlines()
        assert len(rows) == 400 and all(re.fullmatch(f"[0-9a-fA-F]{{{width}}}", row) for row in rows)
        print(f"PASS {name}, {len(rows)} rows, {width} hex digits/row")

    ps = (ROOT / UART / "build_v2.ps1").read_text(encoding="utf-8-sig")
    for token in ("quartus_sh.exe", "create_project.tcl", "'--flow', 'compile', 'kalman_de2i_150'",
                  "create_projects.tcl", "'--flow', 'compile', 'kf_jtag'", "rom_meas.hex", "rom_exp.hex"):
        assert token in ps
    print("PASS build_v2.ps1 source, ROM and compile routes by static inspection")


if __name__ == "__main__":
    main()
