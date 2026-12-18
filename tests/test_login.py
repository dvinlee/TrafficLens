"""Tes login: hash password, cookie sesi, batas percobaan, dan pembatasan peran (butuh Node).

Servernya tiruan kecil (tests/server_tiruan.mjs), bukan Vercel. Password dan secret dibuat
acak setiap kali tes berjalan, jadi tidak ada yang tertulis di sini.
"""

import http.client
import json
import os
import re
import secrets
import shutil
import subprocess
from pathlib import Path

import pytest

import buat_hash

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="Node tidak terpasang")
WEB = Path("web")
COOKIE = "__Host-trafficlens"
PASSWORDS = {name: f"{name} é {secrets.token_urlsafe(12)}" for name in ("pengguna", "operator")}
ENV = {**{buat_hash.VARIABLES[name]: buat_hash.make_hash(p) for name, p in PASSWORDS.items()},
       buat_hash.VARIABLES["rahasia"]: secrets.token_urlsafe(48)}


def node(script, env=ENV):
    """Jalankan modul dengan isi api/_inti.js; hasilnya JSON dari baris terakhir."""
    script = f'import * as inti from "./web/api/_inti.js"; const env = process.env;\n{script}'
    done = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, encoding="utf-8",
                          env={**os.environ, **env})
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout.splitlines()[-1])


class Server:
    def __init__(self, env):
        clean = {k: v for k, v in os.environ.items() if k not in buat_hash.VARIABLES.values()}
        self.process = subprocess.Popen(["node", "tests/server_tiruan.mjs"], stdout=subprocess.PIPE,
                                        stderr=subprocess.DEVNULL, encoding="utf-8", env={**clean, **env})
        self.port = int(self.process.stdout.readline().split()[1])
        self.addresses = 0

    def ask(self, method, path, body=None, cookie=None, **headers):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        headers = {k.replace("_", "-"): v for k, v in headers.items() if v is not None}
        if cookie:
            headers["Cookie"] = f"{COOKIE}={cookie}"
        connection.request(method, path, body, headers)
        answer = connection.getresponse()
        answer.text = answer.read()
        connection.close()
        return answer

    def login(self, account, password, ip=None, **changes):
        if ip is None:  # alamat baru, supaya tes lain tidak ikut terhitung
            self.addresses += 1
            ip = f"10.0.0.{self.addresses}"
        headers = {"Origin": f"http://127.0.0.1:{self.port}", "Content-Type": "application/json", "X-Tes-IP": ip, **changes}
        return self.ask("POST", "/api/login", json.dumps({"akun": account, "password": password}), **headers)

    def cookie(self, account):
        answer = self.login(account, PASSWORDS[account])
        assert answer.status == 200, answer.text
        return re.match(rf"{COOKIE}=([^;]+);", answer.getheader("Set-Cookie"))[1]

    def stop(self):
        self.process.terminate()
        self.process.wait(10)


@pytest.fixture(scope="module")
def server():
    server = Server(ENV)
    yield server
    server.stop()


# --- password ---------------------------------------------------------------
def test_python_hash_is_read_by_node():
    result = node(f"""
const hash = inti.bacaHash(env.AKUN_OPERATOR_HASH), benar = {json.dumps(PASSWORDS["operator"])};
console.log(JSON.stringify([await inti.cocok(benar, hash), await inti.cocok(benar.normalize("NFD"), hash),
  await inti.cocok(benar + "x", hash), await inti.cocok("", hash), await inti.cocok({json.dumps(PASSWORDS["pengguna"])}, hash)]));""")
    assert result == [True, True, False, False, False]


def test_hash_is_salted_and_hides_the_password():
    password = PASSWORDS["operator"]
    first, second = buat_hash.make_hash(password), buat_hash.make_hash(password)
    assert first != second and password not in first
    assert re.fullmatch(r"scrypt:32768:8:3:[\w-]{22}:[\w-]{43}", first)


@pytest.mark.parametrize("password", ["pendek", "x" * 201, "ada\x16karakter aneh", " diawali spasi"])
def test_bad_passwords_are_refused(password):
    with pytest.raises(ValueError):
        buat_hash.make_hash(password)


def test_broken_hashes_are_refused():
    good = ENV["AKUN_OPERATOR_HASH"]
    broken = ["", "polos", good[:-1], good.replace("32768", "1024"), good.replace("32768", "32767"), good.replace(":8:3:", ":8:99:")]
    assert node(f"console.log(JSON.stringify({json.dumps(broken)}.map(h => inti.bacaHash(h) === null)))") == [True] * 6


def test_script_prints_the_value_but_not_the_password(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["buat_hash.py", "operator"])
    monkeypatch.setattr(buat_hash, "getpass", lambda _: PASSWORDS["operator"])
    buat_hash.main()
    text = capsys.readouterr().out
    assert "AKUN_OPERATOR_HASH" in text and "scrypt:" in text and PASSWORDS["operator"] not in text
    answers = iter([PASSWORDS["operator"], PASSWORDS["pengguna"]])
    monkeypatch.setattr(buat_hash, "getpass", lambda _: next(answers))
    with pytest.raises(SystemExit):
        buat_hash.main()


# --- cookie sesi ------------------------------------------------------------
def test_session_token_rules():
    result = node("""
const t = 2_000_000_000, sah = inti.buatSesi("pengguna", env, t), [isi, tanda] = sah.split(".");
const ubah = o => Buffer.from(JSON.stringify(o)).toString("base64url");
const palsu = ubah({ ...JSON.parse(Buffer.from(isi, "base64url")), akun: "operator" });
const cek = (token, kini = t, e = env) => inti.periksaSesi(token, e, kini);
console.log(JSON.stringify({
  sah: cek(sah), akhir: cek(sah, t + 8 * 3600 - 1) !== null,
  ditolak: [cek(sah, t + 8 * 3600), cek(`${palsu}.${tanda}`), cek(`${isi}.${"A".repeat(43)}`), cek(isi), cek(""), cek(undefined),
    cek(sah, t, { ...env, SESI_RAHASIA: "x".repeat(48) }), cek(sah, t - 60)],
  admin: cek(inti.buatSesi("operator", env, t)).peran }));""")
    assert result["sah"] == {"akun": "pengguna", "peran": "user", "habis": 2_000_000_000 + 8 * 3600}
    assert result["akhir"] and result["admin"] == "admin"
    assert result["ditolak"] == [None] * 8


def test_login_cookie_me_and_logout(server):
    answer = server.login("operator", PASSWORDS["operator"])
    assert answer.status == 200 and json.loads(answer.text) == {"akun": "operator", "peran": "admin"}
    parts = answer.getheader("Set-Cookie").split("; ")
    assert set(parts[1:]) == {"Path=/", "Max-Age=28800", "HttpOnly", "Secure", "SameSite=Lax"}
    cookie = parts[0].split("=", 1)[1]
    me = server.ask("GET", "/api/me", cookie=cookie)
    assert me.getheader("Cache-Control") == "no-store"
    assert json.loads(me.text).items() >= {"masuk": True, "akun": "operator", "peran": "admin"}.items()
    assert json.loads(server.ask("GET", "/api/me").text) == {"masuk": False}
    assert json.loads(server.ask("GET", "/api/me", cookie=cookie[:-4] + "AAAA").text) == {"masuk": False}
    out = server.ask("POST", "/api/logout", cookie=cookie, Origin=f"http://127.0.0.1:{server.port}")
    assert out.status == 200 and out.getheader("Set-Cookie").startswith(f"{COOKIE}=; Path=/; Max-Age=0;")


def test_wrong_login_never_gives_a_cookie(server):
    wrong = [server.login("operator", PASSWORDS["pengguna"]), server.login("tidak-ada", PASSWORDS["operator"]),
             server.login("__proto__", PASSWORDS["operator"])]
    assert {a.status for a in wrong} == {401} and {a.getheader("Set-Cookie") for a in wrong} == {None}
    assert len({a.text for a in wrong}) == 1  # tidak membocorkan akun mana yang ada


def test_login_only_from_this_site(server):
    password = PASSWORDS["operator"]
    assert server.login("operator", password, Origin="https://situs-lain.test").status == 403
    assert server.login("operator", password, Origin=None).status == 403
    assert server.login("operator", password, **{"Content-Type": "application/x-www-form-urlencoded"}).status == 415
    assert server.login("operator", "x" * 3000).status == 413
    assert server.login("operator", "").status == 400
    assert server.ask("POST", "/api/logout", Origin="https://situs-lain.test").status == 403
    assert server.ask("GET", "/api/login").status == 405


# --- batas percobaan --------------------------------------------------------
def test_five_failures_block_one_address(server):
    ip = "192.0.2.7"
    assert [server.login("operator", "salah", ip=ip).status for _ in range(4)] == [401] * 4
    # akun lain yang berhasil login tidak menghapus hitungannya
    assert server.login("pengguna", PASSWORDS["pengguna"], ip=ip).status == 200
    assert server.login("operator", "salah", ip=ip).status == 401
    blocked = server.login("operator", PASSWORDS["operator"], ip=ip)  # password benar pun ditolak
    assert blocked.status == 429 and 0 < int(blocked.getheader("Retry-After")) <= 600
    assert "Terlalu banyak percobaan" in json.loads(blocked.text)["pesan"]
    assert server.login("operator", PASSWORDS["operator"], ip="192.0.2.8").status == 200


def test_block_ends_after_ten_minutes():
    result = node("""
const p = new inti.Pembatas(), t = 1000;
const a = [0, 1, 2, 3, 4, 5].map(i => p.catat("x", t + i));
console.log(JSON.stringify([a, p.catat("x", t + 599), p.catat("x", t + 600), p.catat("x", t + 600)]));""")
    assert result == [[0, 0, 0, 0, 0, 595], 1, 0, 1]


def test_parallel_guesses_are_counted():
    result = node("""
const p = new inti.Pembatas(), minta = () => new Request("https://s.test/api/login", { method: "POST",
  headers: { origin: "https://s.test", host: "s.test", "content-type": "application/json", "x-forwarded-for": "1.2.3.4" },
  body: JSON.stringify({ akun: "operator", password: "tebakan" }) });
const r = await Promise.all(Array.from({ length: 12 }, () => inti.login(minta(), env, p)));
console.log(JSON.stringify(r.map(x => x.status).sort()));""")
    assert result == [401] * 5 + [429] * 7


# --- pembatasan peran -------------------------------------------------------
GATED = ["/index.html", "/js/utama.js", "/js/kendali.js", "/data/simulasi.json", "/media/k04.mp4", "/model/yolo11n.onnx",
         "/sw.js", "/README.md", "/api/_inti.js", "/middleware.js", "/package.json"]
OPEN = ["/login.html", "/js/login.js", "/js/sesi.js", "/style.css", "/ikon.svg", "/fonts/dm-sans-latin.woff2"]


def test_without_login_only_the_login_page_opens(server):
    for path in OPEN:
        assert server.ask("GET", path).status == 200, path
    for path in GATED + ["/js/operator.js", "/berkas-baru.json"]:
        assert server.ask("GET", path).status == (302 if path.endswith(".html") else 401), path
    for answer in (server.ask("GET", "/"), server.ask("GET", "/data/simulasi.json", **{"Sec-Fetch-Mode": "navigate"})):
        assert answer.status == 302 and answer.getheader("Location").endswith("/login.html")
        assert answer.getheader("Cache-Control") == "no-store" and answer.text == b""


# Kendali Operator, Video Sendiri, dan Kamera Langsung. Deteksi Klip memakai berkas biasa.
ADMIN_ONLY = ["/js/operator.js", "/js/sendiri.js", "/js/kamera.js", "/js/langsung.js", "/js/langsung_inti.js",
              "/js/mesin.js", "/js/deteksi_inti.js", "/js/deteksi_kerja.js", "/sw.js", "/model/yolo11n.onnx",
              "/pustaka/ort.wasm.min.js", "/pustaka/ort-wasm-simd-threaded.mjs", "/pustaka/ort-wasm-simd-threaded.wasm",
              "/pustaka/LICENSE"]
FOR_EVERYONE = ["/", "/js/utama.js", "/js/kendali.js", "/js/klip.js", "/js/halaman.js", "/data/simulasi.json",
                "/data/deteksi.json", "/data/klip.json", "/media/k04.mp4"]


def test_only_admin_gets_the_operator_page(server):
    user, admin = server.cookie("pengguna"), server.cookie("operator")
    for path in FOR_EVERYONE:
        assert server.ask("GET", path, cookie=user).status == server.ask("GET", path, cookie=admin).status == 200, path
    assert server.ask("GET", "/js/operator.js", cookie=admin).status == 200
    refused = server.ask("GET", "/js/operator.js", cookie=user)
    assert refused.status == 403 and b"ISI_OPERATOR" not in refused.text
    for path in ("/js/%6fperator.js", "/js/OPERATOR.js", "/js/operator.js/", "/js/operator.js?x=1", "/js//operator.js",
                 "/js/%256fperator.js", "/js/x/..%2foperator.js", "/js%5coperator.js", "/%"):
        assert server.ask("GET", path, cookie=user).status in (400, 403), path


def test_only_admin_gets_live_detection(server):
    """Video Sendiri dan Kamera Langsung: skrip, pekerja, model, dan pustaka WASM ditolak di server."""
    user, admin = server.cookie("pengguna"), server.cookie("operator")
    for path in ADMIN_ONLY:
        assert server.ask("GET", path, cookie=admin).status == 200, path
        refused = server.ask("GET", path, cookie=user)
        assert refused.status == 403 and refused.text == "Hanya untuk akun operator".encode(), path
        assert server.ask("GET", path).status == 401, path
    for path in ("/model", "/pustaka/", "/MODEL/yolo11n.onnx", "/Pustaka/ort.wasm.min.js", "/js/Sendiri.js",
                 "/model/%79olo11n.onnx", "/js/x/..%2fkamera.js", "/pustaka//LICENSE", "/sw.js/"):
        assert server.ask("GET", path, cookie=user).status in (400, 403), path


def test_everything_needed_before_login_is_open():
    text = (WEB / "login.html").read_text(encoding="utf-8") + (WEB / "style.css").read_text(encoding="utf-8")
    needed = {f"/{t}" for t in re.findall(r'(?:src|href)="([^":#]+)"', text) + re.findall(r'url\("([^"]+)"\)', text)}
    assert needed | {"/login.html"} == set(OPEN) | {"/fonts/space-grotesk-latin.woff2"}


@pytest.mark.parametrize("change", [{"SESI_RAHASIA": ""}, {"SESI_RAHASIA": "pendek"}, {"AKUN_OPERATOR_HASH": ""},
                                    {"AKUN_PENGGUNA_HASH": "polos"}])
def test_missing_settings_close_the_site(change):
    server = Server({**ENV, **change})
    try:
        answers = [server.login("operator", PASSWORDS["operator"]), server.ask("GET", "/api/me")]
        assert [a.status for a in answers] == [503, 503]
        assert not any(name.encode() in a.text for a in answers for name in ENV)  # rinciannya hanya di log
        assert server.ask("GET", "/").status == 302 and server.ask("GET", "/js/operator.js").status == 401
        assert server.ask("GET", "/login.html").status == 200
    finally:
        server.stop()


# --- mode demo --------------------------------------------------------------
RUN_SESSION = """
const lihat = async (alamat, jawaban) => {
  const simpan = new Map(), konteks = require("vm").createContext({ location: new URL(alamat), URLSearchParams,
    sessionStorage: { getItem: k => simpan.get(k) ?? null, setItem: (k, v) => simpan.set(k, v) },
    fetch: async () => { if (!jawaban) throw new Error("putus"); return jawaban; } });
  require("vm").runInContext(require("fs").readFileSync("web/js/sesi.js", "utf8"), konteks);
  try { const s = await konteks.bacaSesi(); return `${s.demo ? "demo" : "server"} ${s.masuk ? s.peran : "-"}`; } catch (e) { return "GALAT"; }
};
const html = { json: async () => { throw new SyntaxError(); } }, json = isi => ({ json: async () => isi });
const masuk = json({ masuk: true, akun: "pengguna", peran: "user" }), rusak = json({ pesan: "Login belum diatur" });
(async () => console.log(JSON.stringify([
  await lihat("file:///C:/web/index.html", null), await lihat("file:///C:/web/index.html?demo=operator", null),
  await lihat("http://127.0.0.1:8000/index.html?demo=pengguna", html), await lihat("http://localhost/?demo=constructor", html),
  await lihat("http://localhost:3000/?demo=operator", masuk), await lihat("http://localhost:3000/?demo=operator", rusak),
  await lihat("https://situs.vercel.app/?demo=operator", masuk),
  await lihat("https://situs.vercel.app/?demo=operator", html), await lihat("https://situs.vercel.app/?demo=operator", null),
  await lihat("https://situs.vercel.app/?demo=operator", rusak), await lihat("https://localhost.situs.test/?demo=operator", html),
])))();
"""


def test_demo_mode_only_on_this_computer():
    out = subprocess.run(["node", "-e", RUN_SESSION], capture_output=True, encoding="utf-8", check=True).stdout
    assert json.loads(out) == ["demo -", "demo admin", "demo user", "demo -", "server user", "GALAT",
                               "server user", "GALAT", "GALAT", "GALAT", "GALAT"]


def test_login_page_says_what_it_is():
    text = (WEB / "login.html").read_text(encoding="utf-8")
    assert "Autentikasi prototipe: dua akun dummy, tanpa pendaftaran dan database" in text
    assert "MODE DEMO, tanpa server: bukan login." in text and "https://github.com/dvinlee/TrafficLens" in text
    assert 'method="post"' in text  # kalau JavaScript gagal, password tidak masuk ke alamat


def test_no_password_or_secret_in_the_repo():
    names = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], capture_output=True, text=True, check=True).stdout.splitlines()
    for name in names:
        if Path(name).suffix in (".py", ".js", ".mjs", ".html", ".json", ".md") and Path(name).is_file():
            text = Path(name).read_text(encoding="utf-8")
            assert not re.search(r"scrypt:\d+:\d+:\d+:[\w-]{22}:[\w-]{43}", text), name
            assert not re.search(r"SESI_RAHASIA[\"']?\s*[:=]\s*[\"']?[\w-]{32,}", text), name
