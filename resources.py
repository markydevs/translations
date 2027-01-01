"""Pinned public downloads. This module receives no document contents."""

from __future__ import annotations

import hashlib
import os
import shutil
import ssl
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable
from urllib.error import URLError
from urllib.request import Request, urlopen

import certifi

Progress = Callable[[str, int, int], None]


class Cancelled(Exception):
    pass


def quiet(message: str, current: int, total: int) -> None:
    pass


def model_dir() -> Path:
    if override := os.getenv("SCHOLARLY_HOME"):
        return Path(override).expanduser()
    if sys.platform == "darwin":
        root = Path.home() / "Library" / "Application Support"
    elif sys.platform == "win32":
        root = Path(os.getenv("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    else:
        root = Path(os.getenv("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    return root / "Parallel"


@dataclass(frozen=True)
class Asset:
    name: str
    url: str
    size: int
    digest: str

    @property
    def path(self) -> Path:
        return model_dir() / self.name

    def installed(self) -> bool:
        return self.path.is_file() and self.path.stat().st_size == self.size

    def get(self, report: Progress = quiet, offline: bool = False) -> Path:
        path = self.path
        label = path.name.split(".traineddata")[0]
        if self.installed():
            report("Checking " + label, 0, 0)
            if self._valid(path, report):
                return path
        if offline:
            raise ValueError(
                f"{label} needs a verified download. Reconnect and turn off offline mode."
            )
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_suffix(path.suffix + ".part")
        n = part.stat().st_size if part.exists() else 0
        if n == self.size and self._valid(part, report):
            part.replace(path)
            return path
        if n >= self.size:
            part.unlink()
            n = 0
        if shutil.disk_usage(path.parent).free < self.size - n + 20_000_000:
            raise OSError(f"Free at least {(self.size - n) / 1e6 + 20:.0f} MB for {label}.")
        report("Downloading " + label, n, self.size)
        req = Request(self.url, headers={"Range": f"bytes={n}-"} if n else {})
        ctx = ssl.create_default_context()
        ctx.load_verify_locations(certifi.where())
        try:
            with urlopen(req, context=ctx, timeout=45) as response:
                if response.status == 200:
                    n = 0
                elif response.status != 206 or not response.headers.get(
                    "Content-Range", ""
                ).startswith(f"bytes {n}-"):
                    raise OSError("Unexpected download range.")
                with part.open("ab" if n else "wb") as f:
                    while data := response.read(1024 * 1024):
                        n += len(data)
                        if n > self.size:
                            raise OSError("Unexpected download size.")
                        f.write(data)
                        report("Downloading " + label, n, self.size)
        except (OSError, URLError) as e:
            raise RuntimeError(
                f"Download interrupted for {label}. Check your connection and retry. {e}"
            ) from e
        if n < self.size:
            raise RuntimeError("Incomplete download. Try again to resume.")
        if not self._valid(part, report):
            part.unlink(missing_ok=True)
            raise RuntimeError(f"Download verification failed for {label}. Try again.")
        part.replace(path)
        return path

    def _valid(self, path: Path, report: Progress) -> bool:
        h = hashlib.sha256()
        with path.open("rb") as f:
            while block := f.read(8 * 1024 * 1024):
                h.update(block)
                report("Verifying " + self.path.name, f.tell(), self.size)
        return h.hexdigest() == self.digest


MODELS = {
    "reader": Asset(
        "reader/Qwen3.5-2B-Q4_K_M.gguf",
        "https://huggingface.co/unsloth/Qwen3.5-2B-GGUF/resolve/"
        "f6d5376be1edb4d416d56da11e5397a961aca8ae/Qwen3.5-2B-Q4_K_M.gguf",
        1280835840,
        "aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223",
    ),
    "scholar": Asset(
        "scholar/Qwen3.5-4B-Q4_K_M.gguf",
        "https://huggingface.co/unsloth/Qwen3.5-4B-GGUF/resolve/"
        "e87f176479d0855a907a41277aca2f8ee7a09523/Qwen3.5-4B-Q4_K_M.gguf",
        2740937888,
        "00fe7986ff5f6b463e62455821146049db6f9313603938a70800d1fb69ef11a4",
    ),
}

OCR_BASE = "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/88169441a5a6de8aa40939d709b3db1ab4270774/"
LANGUAGES = {
    "af": ("Afrikaans", "afr"),
    "am": ("Amharic", "amh"),
    "ar": ("Arabic", "ara"),
    "az": ("Azerbaijani", "aze"),
    "be": ("Belarusian", "bel"),
    "bg": ("Bulgarian", "bul"),
    "bn": ("Bengali", "ben"),
    "bs": ("Bosnian", "bos"),
    "ca": ("Catalan", "cat"),
    "cs": ("Czech", "ces"),
    "cy": ("Welsh", "cym"),
    "da": ("Danish", "dan"),
    "de": ("German", "deu"),
    "el": ("Greek", "ell"),
    "en": ("English", "eng"),
    "es": ("Spanish", "spa"),
    "et": ("Estonian", "est"),
    "eu": ("Basque", "eus"),
    "fa": ("Persian", "fas"),
    "fi": ("Finnish", "fin"),
    "fr": ("French", "fra"),
    "ga": ("Irish", "gle"),
    "gl": ("Galician", "glg"),
    "grc": ("Ancient Greek", "grc"),
    "gu": ("Gujarati", "guj"),
    "he": ("Hebrew", "heb"),
    "hi": ("Hindi", "hin"),
    "hr": ("Croatian", "hrv"),
    "hu": ("Hungarian", "hun"),
    "hy": ("Armenian", "hye"),
    "id": ("Indonesian", "ind"),
    "is": ("Icelandic", "isl"),
    "it": ("Italian", "ita"),
    "ja": ("Japanese", "jpn"),
    "ka": ("Georgian", "kat"),
    "kn": ("Kannada", "kan"),
    "ko": ("Korean", "kor"),
    "la": ("Latin", "lat"),
    "lt": ("Lithuanian", "lit"),
    "lv": ("Latvian", "lav"),
    "ml": ("Malayalam", "mal"),
    "mr": ("Marathi", "mar"),
    "ms": ("Malay", "msa"),
    "ne": ("Nepali", "nep"),
    "nl": ("Dutch", "nld"),
    "no": ("Norwegian", "nor"),
    "pa": ("Punjabi", "pan"),
    "pl": ("Polish", "pol"),
    "pt": ("Portuguese", "por"),
    "ro": ("Romanian", "ron"),
    "ru": ("Russian", "rus"),
    "sk": ("Slovak", "slk"),
    "sl": ("Slovenian", "slv"),
    "sr": ("Serbian", "srp"),
    "sv": ("Swedish", "swe"),
    "syr": ("Syriac", "syr"),
    "ta": ("Tamil", "tam"),
    "te": ("Telugu", "tel"),
    "th": ("Thai", "tha"),
    "tr": ("Turkish", "tur"),
    "uk": ("Ukrainian", "ukr"),
    "ur": ("Urdu", "urd"),
    "vi": ("Vietnamese", "vie"),
    "xcl": ("Classical Armenian", "hye"),
    "yi": ("Yiddish", "yid"),
    "zh": ("Simplified Chinese", "chi_sim"),
    "zh-tw": ("Traditional Chinese", "chi_tra"),
}

_OCR_FILES = {
    "afr": (2652786, "126d480bfae95be2a911ed4916465e27bde75fea2da631e21b96762e5f239646"),
    "amh": (5470094, "3ec3311833a108e07d58a1152b00c0cf1848752e4f85769d46e8ca2b718a2ccc"),
    "ara": (1432056, "e3206d3dc87fd50c24a0fb9f01838615911d25168f4e64415244b67d2bb3e729"),
    "aze": (3524817, "210ba5749b231d01ef65567864ac55e9354ee70ccb488629ee64bf5712e3cd31"),
    "bel": (3692098, "9c6668a0b202f3dcfe074b64620d108e1902ca7498a40b5a11b4a3da6112d58f"),
    "ben": (855841, "31163084c279aaebd376216f0c3d5c17ad4b5fee8db49dae79c20000b5de5964"),
    "bos": (2498242, "6cc8cc87cf1afbfa6a41febb725dbadb14bed96a46685906440a6eb8a7892f04"),
    "bul": (1675212, "aebc9b0fcc8cfaf8a9f38a02bb7b85052bd850744696a2c11cf0081820e5b21e"),
    "cat": (1146012, "250db73cd5b380d2798581295dc12f20d0828cdb335a65d833d12dfdbf57117d"),
    "ces": (3795684, "934bcaf97ef3348413263331131c9fa7f55f30db333c711929c124fb635f7e1b"),
    "chi_sim": (2469156, "a5fcb6f0db1e1d6d8522f39db4e848f05984669172e584e8d76b6b3141e1f730"),
    "chi_tra": (2366642, "529c5b5797d64b126065cd55f2bb4c7fd7b15790798091b1ff259941a829330b"),
    "cym": (2208919, "7f6ee3374749645a7c92dfe773f5c3d6492194d371712ecfd775edc53c363fb4"),
    "dan": (2580059, "acb1fd074487a31d1294fcdfd7d7c673467ffd8aeacb2ccd61ebcbf04eb4e2fa"),
    "deu": (1525436, "19d219bbb6672c869d20a9636c6816a81eb9a71796cb93ebe0cb1530e2cdb22d"),
    "ell": (1419514, "4fba8a0b461038d51f1c20d043d4f2ac38c4e778f1b90830847f7bd8fa3ba726"),
    "eng": (4113088, "7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2"),
    "est": (4458101, "515d4a773682b286369511e83fe412bcff16a92a886f99c761c1d760a7e30456"),
    "eus": (5175921, "40e7418296c355d9fd9ca843d115c51e740089e576e887443e61704823cd6624"),
    "fas": (431500, "db1c0a91208aff00d3cf1ed2c1d23f76419afd5f024688b4f71adc3f2ce4a505"),
    "fin": (7865732, "61a04cd62b507c3d9ae0e1cda399e6715ebf49dea9df47897c8acdcd3bd3e13c"),
    "fra": (1130365, "ced037562e8c80c13122dece28dd477d399af80911a28791a66a63ac1e3445ca"),
    "gle": (1181824, "2fe9ba6119aac7e2a20d6cfb69ed91afe9520f41bc7e3a903f84280f2663858d"),
    "glg": (2554555, "7947619c5544d86849f563bd737ad90dbea9f5319fbd838c4747a7a1cd40b260"),
    "grc": (2246328, "57b735557eeb67503803cf9f99786dd0b62417931352601952a0b1a23b6c4759"),
    "guj": (1418394, "fa69658614b4946a9afae8853d67e0689838803dfa3d12c2e35ec53ee6f8df34"),
    "heb": (961404, "11f9e43ab227f786352a50f75c94c2e9906f1baba86d93276da19da7ce0904db"),
    "hin": (1122751, "4c73ffc59d497c186b19d1e90f5d721d678ea6b2e277b719bee4e2af12271825"),
    "hrv": (4103348, "9e515d9832ce259dbab550b1cc6b998f8b929faf2edacaaca981b05adb130571"),
    "hun": (5296273, "35067e7cfe102dcdc953f9a758fdfaa6296b17a1ee6d874ee780fa306430b9fb"),
    "hye": (3463717, "b701d0d95799a716143dedb0197504e56f27a1bb133d6607ff5778c6988cb67c"),
    "ind": (1122661, "69786901da87ab8766c1ea7fbb10b28f2110c14da3f6c8f2735df131fba95d88"),
    "isl": (2278973, "5ec828c363f3f0062c3caf08216677cf5f3c0c981b05fab445123a16b98f10a9"),
    "ita": (2701314, "b8f89e1e785118dac4d51ae042c029a64edb5c3ee42ef73027a6d412748d8827"),
    "jpn": (2471260, "1f5de9236d2e85f5fdf4b3c500f2d4926f8d9449f28f5394472d9e8d83b91b4d"),
    "kan": (3608331, "bd31e6b6ae93271e3bcf5383d306d8eefbb91542937cd6d735a5930c970e61d8"),
    "kat": (2524769, "557abb6f1c68bc1b286f1bdd00bb6b82f85a427a91899807dab6c2f6c7986731"),
    "kor": (1677415, "6b85e11d9bbf07863b97b3523b1b112844c43e713df8b66418a081fd1060b3b2"),
    "lat": (3187463, "3859d8ba60404f4b79830622625bbc76fb4ee2808eac1ad360ffa77f0a533328"),
    "lav": (2717247, "7d9eaf22254b381f18b806cd6cb647862a397a7221adbce3e22cc421793a8847"),
    "lit": (3154896, "1e383df5b055583bc01cb5764ecdf74c540753f2cb3f8205e7105361da4bc989"),
    "mal": (5275996, "bd05cbf1b197e7810d2903419aedb06f9ef77bfedf50b358673c1d18d707cdb4"),
    "mar": (2118233, "0ba3f2d116972e72fe9e176bc84c38e81dfb6670f4ed1f7f6c8e16a27da7cb61"),
    "msa": (1747801, "e41a3e5febfec50c90371eb1cbb17a48b10cad387900e3420b1f134c1b766cba"),
    "nep": (1002911, "280ba9450b4f21afbf5985e0de87857b75a972577c50ef0603c141ddde4f1cb8"),
    "nld": (6050296, "ced0e5e046a84c908a6aa7accbef9a232c4a5d9a8276691b81c6ee64d02963f6"),
    "nor": (3610079, "0451eb4f8049ae78196806bf878a389a2f40f1386fe038568cf4441226ba6ef2"),
    "pan": (497721, "1ec0907fc3534065ea9ae190c6bb7ec9e5c74fd9d2fa996aaec7407f11ad8131"),
    "pol": (4765518, "c4476cdbc0e33d898d32345122b7be1cbf85ace15f920f06c7714756e1ef79b2"),
    "por": (1982756, "c4932b937207a9514b7514d518b931a99938c02a28a5a5a553f8599ed58b7deb"),
    "ron": (2376323, "9adfde6b51ba4b97efd10ea37c3070fd3fc2bad7815e81f5c3c198cd96216cc9"),
    "rus": (3861738, "e16e5e036cce1d9ec2b00063cf8b54472625b9e14d893a169e2b0dedeb4df225"),
    "slk": (4427661, "fbcc400a9c74c6a13d922fcb1211b655d1b165387b675ed75cd2dbd756b974a5"),
    "slv": (3003829, "b937632c17ce5fdf20535d25feec044da10a0c4c8234f4302d5606fd671cf60d"),
    "spa": (2294433, "6f2e04d02774a18f01bed44b1111f2cd7f3ba7ac9dc4373cd3f898a40ea6b464"),
    "srp": (2149931, "aa41ae3d9cc705e60d398ab38a5c3cc8b772c0d420c7d4f0859beb13d0e321b6"),
    "swe": (4167034, "f7304988d41f833efebcc2d529df54b1903ecebbc3da1faabd19a0fddd4fe586"),
    "syr": (2207208, "7435b43466da8343619bdc43c4da8dc8581f21aab3337fa1bd22ed8a8c10af04"),
    "tam": (3237963, "d02fbec24be4b07e32e80d0ccfc3b6b67a3c5d61c9d0a7c8532677990912c6ec"),
    "tel": (2769654, "d10691fddd5b67802e1c12800ebb321d3b8bcd8d24a2ac3ff206f93188c04ab5"),
    "tha": (1072600, "294227cc2d1292b0acb28d61d4115c88252b96d466ca90b417cf4cf0c67bf07c"),
    "tur": (4550554, "7393381111e1152420fc4092cb44eef4237580d21b92bf30d7d221aad192c6b7"),
    "ukr": (3825102, "d59e53e2bded32f4445f124b4b00240fcac7e8044c003ab822ccb94f0b3db59b"),
    "urd": (1398718, "62e8250ce2a994106e313a82e26a516a39e2cf159d0ce3c5b5008387fd0d555f"),
    "vie": (531275, "79df64caf7bcfb2a27df5042ecb6121e196eada34da774956995747636d5bfa1"),
    "yid": (545606, "f9a3d74076460a505dc0c6b59a0f5bd1108c6436d570954223b3695988d1666d"),
}

OCR = {
    k: Asset(f"ocr/{k}.traineddata", OCR_BASE + k + ".traineddata", size, digest)
    for k, (size, digest) in _OCR_FILES.items()
}
