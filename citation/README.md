# Citation 300: verbinding meten

`citation_monitor.py` controleert elke 15 seconden de router, de speaker, Google Cast
en de vindbaarheid in het netwerk. Het script leest alleen uit en wijzigt niets.

Nodig: Python 3.8+ op een computer in hetzelfde netwerk, liefst met een netwerkkabel
en met de slaapstand uit.

```
python citation_monitor.py zoek
python citation_monitor.py meet 192.168.1.50 --router 192.168.1.1
```

Laat het minstens een dag lopen en stop met Ctrl+C. Vervang de IP-adressen door die van jou.

| Uitkomst | Betekenis | Eerste stap |
|---|---|---|
| `SPEAKER_WEG` | Speaker valt van de wifi | Apart 2,4GHz-netwerk, zonder mesh voor de speaker |
| `CAST_HANGT` | Wifi werkt, Google Cast niet | Speaker herstarten, daarna reset en opnieuw instellen |
| `ONVINDBAAR` | Alles werkt, maar telefoon ziet hem niet | Multicast, IGMP snooping en client-isolatie in de router nakijken |
| `NETWERK_WEG` | Router onbereikbaar | Router of deze computer |

Kijk bij `SPEAKER_WEG` ook naar wissels van accesspoint: die wijzen op mesh als oorzaak.
Niet elke firmware geeft die gegevens vrij; dan blijven die kolommen leeg.
