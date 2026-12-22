import os
import sys
from types import SimpleNamespace

import pytest

from studio import bootstrap
from studio.util import decode_output, decoded, run_text


def _windows_oem_code_page():
    if os.name != "nt":
        return None
    import ctypes

    return ctypes.windll.kernel32.GetOEMCP()


GBK_ONLY = pytest.mark.skipif(
    _windows_oem_code_page() != 936,
    reason="needs a Windows console code page that is not UTF-8 (cp936)",
)


def test_decode_output_keeps_utf8_ascii_and_existing_text():
    assert decode_output(None) == ""
    assert decode_output("") == ""
    assert decode_output("already text") == "already text"
    assert decode_output(b"ffmpeg version 7.1") == "ffmpeg version 7.1"
    assert decode_output("版本".encode("utf-8")) == "版本"


def test_decode_output_never_raises_on_bytes_that_are_not_utf8():
    # neither valid UTF-8 nor complete in every fallback code page
    text = decode_output(b"\xb0\xe6\xff\xfe\x81\x40")
    assert isinstance(text, str)
    assert "Traceback" not in text


@GBK_ONLY
def test_decode_output_reads_the_windows_console_code_page():
    assert decode_output("Microsoft Windows [版本 10.0.26200]".encode("gbk")) == "Microsoft Windows [版本 10.0.26200]"


def test_run_text_returns_text_from_a_real_process_writing_non_utf8_bytes():
    result = run_text(
        [sys.executable, "-c",
         "import sys; sys.stdout.buffer.write(b'\\xb0\\xe6\\xb1\\xbe ok\\n'); sys.stderr.buffer.write(b'\\x81')"],
        30,
    )
    assert result.returncode == 0
    assert isinstance(result.stdout, str) and result.stdout.endswith(" ok\n")
    assert isinstance(result.stderr, str)


@GBK_ONLY
def test_run_text_preserves_legacy_code_page_text_from_a_real_process():
    result = run_text([sys.executable, "-c", "import sys; sys.stdout.buffer.write('版本'.encode('gbk'))"], 30)
    assert result.stdout == "版本"


def test_decoded_converts_an_injected_runner_result_in_place():
    result = decoded(SimpleNamespace(returncode=0, stdout=b"\xb0\xe6\xb1\xbe", stderr=None))
    assert result.stderr == "" and isinstance(result.stdout, str)


def test_injected_runner_probe_decodes_bytes_from_a_fake_runner(tmp_path, monkeypatch):
    from studio.krita import probe_krita

    exe = tmp_path / "krita.exe"
    exe.write_text("placeholder")
    monkeypatch.setattr("studio.krita.find_krita", lambda executable=None: str(exe))

    def fake_run(command, **kwargs):
        assert "text" not in kwargs, "output must be captured as bytes and decoded by the probe"
        return SimpleNamespace(returncode=0, stdout=b"Krita 5.2.9", stderr=b"")

    assert probe_krita(runner=fake_run)["version"] == "Krita 5.2.9"


@pytest.mark.skipif(os.name != "nt", reason="cmd.exe ver is a Windows command")
def test_shell_probe_reports_the_cmd_version_on_any_console_code_page():
    probed = bootstrap._probe_version([os.environ.get("COMSPEC") or "cmd.exe", "/c", "ver"], 15)
    assert probed["status"] == "AVAILABLE"
    assert probed["version"] and "Windows" in probed["version"]


def test_version_probes_keep_working_for_utf8_tools():
    probed = bootstrap._probe_version([sys.executable, "--version"], 30)
    assert probed["status"] == "AVAILABLE"
    assert probed["version"].startswith("Python ")
