"""measure.py — bir programı alt süreç olarak çalıştırıp duvar saati süresi ve CPU süresi ölçer.

NOT (tepe bellek): Linux'ta alt sürecin ru_maxrss değeri, süreç başlatılırken (fork/vfork + exec)
ebeveyn Python sürecinin bellek miktarını da içerebilir. Bu nedenle ana deneylerde tepe bellek,
programların kendisi tarafından (Linux: /proc/self/status VmHWM) raporlanan değerden alınır;
buradaki peak_rss_mb yalnızca yedek bilgidir.

Linux / macOS: os.wait4() ile işletim sisteminin tuttuğu kaynak kullanımı (rusage) okunur:
    ru_maxrss → tepe yerleşik bellek (Linux'ta KB, macOS'ta bayt), ru_utime/ru_stime → CPU süreleri.
    Bu, '/usr/bin/time -v' komutunun kullandığı bilginin aynısıdır.
Windows: psutil ile süreç çalışırken 5 ms aralıkla örneklenir (peak_wset ve cpu_times).
"""
import os
import platform
import subprocess
import time

IS_WINDOWS = platform.system() == "Windows"
IS_MAC = platform.system() == "Darwin"


def run_measured(cmd, cwd=None, timeout=1200):
    """cmd'yi çalıştırır. Dönüş: dict(stdout, stderr, returncode, wall_s, user_s, sys_s, peak_rss_mb)."""
    if IS_WINDOWS:
        return _run_psutil(cmd, cwd, timeout)
    return _run_wait4(cmd, cwd, timeout)


def _run_wait4(cmd, cwd, timeout):
    t0 = time.perf_counter()
    proc = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    # communicate() çıktıyı okur; ardından wait4 ile çocuk sürecin rusage bilgisini alırız.
    # communicate içinde Popen.wait() çağrılmasın diye çıktıları elle okuyoruz.
    out = proc.stdout.read()
    err = proc.stderr.read()
    _, status, ru = os.wait4(proc.pid, 0)
    wall = time.perf_counter() - t0
    proc.returncode = os.waitstatus_to_exitcode(status)
    rss_kb = ru.ru_maxrss / 1024 if IS_MAC else ru.ru_maxrss  # macOS bayt verir
    return {
        "stdout": out, "stderr": err, "returncode": proc.returncode, "wall_s": wall,
        "user_s": ru.ru_utime, "sys_s": ru.ru_stime, "peak_rss_mb": rss_kb / 1024.0,
    }


def _run_psutil(cmd, cwd, timeout):
    import psutil

    t0 = time.perf_counter()
    proc = psutil.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    peak = 0
    user = sys_ = 0.0
    while proc.poll() is None:
        try:
            mi = proc.memory_info()
            peak = max(peak, getattr(mi, "peak_wset", mi.rss))
            ct = proc.cpu_times()
            user, sys_ = ct.user, ct.system
        except psutil.Error:
            pass
        if time.perf_counter() - t0 > timeout:
            proc.kill()
            raise TimeoutError(" ".join(cmd))
        time.sleep(0.005)
    out, err = proc.communicate()
    wall = time.perf_counter() - t0
    return {
        "stdout": out, "stderr": err, "returncode": proc.returncode, "wall_s": wall,
        "user_s": user, "sys_s": sys_, "peak_rss_mb": peak / (1024.0 * 1024.0),
    }
