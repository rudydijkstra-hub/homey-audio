#!/usr/bin/env python3
"""Meet waar de Google-verbinding van een Harman Kardon Citation misgaat.

Alleen Python 3.8+ nodig. Leest alleen uit, wijzigt niets aan de speaker.

  python citation_monitor.py zoek
  python citation_monitor.py meet 192.168.1.50 --router 192.168.1.1

Stop met Ctrl+C; daarna volgt een samenvatting. Alles staat ook in een CSV.
"""
import argparse
import csv
import json
import platform
import shutil
import socket
import struct
import subprocess
import sys
import time
import urllib.request
from collections import Counter
from datetime import datetime

CAST_POORT = 8009
INFO_POORT = 8008
INFO_VELDEN = ("name", "cast_build_revision", "build_version", "uptime",
               "ssid", "bssid", "signal_level", "noise_level")

UITLEG = {
    "OK": "alles bereikbaar",
    "NETWERK_WEG": "router onbereikbaar: probleem zit bij deze computer of de router",
    "SPEAKER_WEG": "router ok, speaker weg: wifi-verbinding van de speaker valt uit",
    "CAST_HANGT": "speaker antwoordt, Google Cast niet: software in de speaker hangt",
    "ONVINDBAAR": "speaker en Cast ok, maar niet vindbaar (mDNS): multicast/mesh-instelling",
}


def ping(ip):
    systeem = platform.system()
    if systeem == "Windows":
        cmd = ["ping", "-n", "1", "-w", "2000", ip]
    elif systeem == "Darwin":
        cmd = ["ping", "-c", "1", "-W", "2000", ip]
    else:
        cmd = ["ping", "-c", "1", "-W", "2", ip]
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return False
    # Windows geeft ook code 0 bij "host onbereikbaar"; alleen een echt antwoord bevat TTL.
    return r.returncode == 0 and b"ttl=" in r.stdout.lower()


def poort_open(ip, poort):
    try:
        with socket.create_connection((ip, poort), timeout=3):
            return True
    except OSError:
        return False


def speaker_info(ip):
    """Statusvelden van de speaker; leeg als de firmware ze niet (meer) geeft."""
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(f"http://{ip}:{INFO_POORT}/setup/eureka_info", timeout=3) as r:
            data = json.loads(r.read(200_000))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {k: data[k] for k in INFO_VELDEN if k in data}


def vind_cast(seconden=3.0):
    """IP-adressen die antwoorden op een mDNS-vraag naar Google Cast."""
    naam = b"".join(bytes([len(d)]) + d for d in (b"_googlecast", b"_tcp", b"local")) + b"\0"
    vraag = struct.pack("!6H", 0, 0, 1, 0, 0, 0) + naam + struct.pack("!2H", 12, 0x8001)
    gevonden = set()
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
        try:
            s.sendto(vraag, ("224.0.0.251", 5353))
        except OSError:
            return gevonden
        eind = time.monotonic() + seconden
        while (rest := eind - time.monotonic()) > 0:
            s.settimeout(rest)
            try:
                data, adres = s.recvfrom(9000)
            except OSError:
                break
            if b"_googlecast" in data:
                gevonden.add(adres[0])
    return gevonden


def oordeel(router, speaker_ping, cast, mdns, mdns_ooit):
    if not (speaker_ping or cast):
        return "SPEAKER_WEG" if router else "NETWERK_WEG"
    if not cast:
        return "CAST_HANGT"
    # Nooit iets gevonden zegt niets: dan blokkeert mogelijk de firewall hier mDNS.
    if mdns_ooit and not mdns:
        return "ONVINDBAAR"
    return "OK"


def zoek():
    ips = sorted(vind_cast(5))
    if not ips:
        print("Niets gevonden. Zoek het IP-adres op in de Google Home-app "
              "(speaker > instellingen > apparaatinformatie) of in je router.")
    for ip in ips:
        info = speaker_info(ip)
        print(f"{ip:15}  {info.get('name', '(naam onbekend)')}  "
              f"firmware: {info.get('cast_build_revision') or info.get('build_version', '?')}")


def samenvatting(teller, storingen, herstarts, wissels, mdns_ooit):
    totaal = sum(teller.values())
    if not totaal:
        return
    print(f"\n--- Samenvatting: {totaal} metingen ---")
    for status, n in teller.most_common():
        print(f"{status:12} {n:6}  {100 * n / totaal:5.1f}%  {UITLEG[status]}")
    print(f"Aantal storingen: {storingen}")
    print(f"Herstarts van de speaker: {herstarts}   Wissels van accesspoint: {wissels}")
    if not mdns_ooit:
        print("Let op: vindbaarheid (mDNS) is niet beoordeeld, er kwam nooit antwoord. "
              "Mogelijk blokkeert de firewall op deze computer dit.")


def meet(ip, router, interval, csv_pad):
    teller, storingen, herstarts, wissels = Counter(), 0, 0, 0
    mdns_ooit, vorige, uptime, bssid = False, None, None, None
    print(f"Meet elke {interval:g}s, log in {csv_pad}. Stop met Ctrl+C.")
    try:
        with open(csv_pad, "a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if f.tell() == 0:
                w.writerow(["tijd", "status", "router", "ping", "cast", "mdns", *INFO_VELDEN])
            while True:
                start = time.monotonic()
                r_ok, p_ok, c_ok = ping(router), ping(ip), poort_open(ip, CAST_POORT)
                m_ok = ip in vind_cast(2)
                mdns_ooit |= m_ok
                info = speaker_info(ip) if (p_ok or c_ok) else {}
                status = oordeel(r_ok, p_ok, c_ok, m_ok, mdns_ooit)
                nu = datetime.now().isoformat(sep=" ", timespec="seconds")

                nieuw = info.get("uptime")
                if isinstance(nieuw, (int, float)):
                    if uptime is not None and nieuw < uptime:
                        herstarts += 1
                        print(f"{nu}  speaker is herstart")
                    uptime = nieuw
                if info.get("bssid"):
                    if bssid and info["bssid"] != bssid:
                        wissels += 1
                        print(f"{nu}  speaker wisselde van accesspoint")
                    bssid = info["bssid"]

                teller[status] += 1
                if status != vorige:
                    print(f"{nu}  {status}: {UITLEG[status]}")
                    if status != "OK" and vorige in (None, "OK"):
                        storingen += 1
                    vorige = status
                w.writerow([nu, status, int(r_ok), int(p_ok), int(c_ok), int(m_ok),
                            *(info.get(k, "") for k in INFO_VELDEN)])
                f.flush()
                time.sleep(max(0, interval - (time.monotonic() - start)))
    except KeyboardInterrupt:
        pass
    samenvatting(teller, storingen, herstarts, wissels, mdns_ooit)


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="actie", required=True)
    sub.add_parser("zoek", help="toon Google Cast-apparaten in huis")
    m = sub.add_parser("meet", help="bewaak één speaker")
    m.add_argument("ip")
    m.add_argument("--router", required=True, help="IP-adres van je router")
    m.add_argument("--interval", type=float, default=15)
    m.add_argument("--csv", default="citation_log.csv")
    a = p.parse_args()
    if a.actie == "zoek":
        zoek()
    else:
        if not shutil.which("ping"):
            sys.exit("Het commando 'ping' ontbreekt op deze computer; zonder ping kan ik niet meten.")
        if not any(ping(a.router) for _ in range(3)):
            sys.exit(f"Router {a.router} antwoordt niet op ping. Controleer het adres, "
                     "of kies een ander apparaat dat altijd aanstaat en op de kabel zit.")
        meet(a.ip, a.router, a.interval, a.csv)


if __name__ == "__main__":
    main()
