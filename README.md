# Baza aplikacji Odcinek

Odcinkowe pomiary prędkości i fotoradary w Polsce, Czechach, Austrii i Niemczech dla aplikacji Odcinek na zegarek Garmin.

Dane © autorzy OpenStreetMap, licencja [ODbL](https://www.openstreetmap.org/copyright). Mogą mieć braki i nieczynne urządzenia.
Co poniedziałek GitHub sam pobiera je od nowa (`.github/workflows/odswiez.yml`).

- `spis.json`: data, numer, liczba wpisów i `k` = [kwadrat, suma kontrolna, …].
- `b/<szerokość * 1000 + długość>.json`: kwadrat mapy 1° z zapasem na brzegach, osobno kraje.
  - `f`, fotoradary, po 4 liczby: szerokość i długość w 1e-5°, limit (0 = nieznany), kierunek jazdy w stopniach (-1 nieznany, -2 oba).
  - `o`, odcinki, po 8 liczb: początek (szerokość, długość, kierunek), koniec (tak samo), długość w m, limit.
- `pobierz.py` pobiera dane z mapy do `dane/`, `buduj.py` robi z nich pliki wyżej.

W kilku tunelach w Austrii, których pomiaru nie ma w mapie, bramki są założone na wjeździe i wyjeździe (lista w `buduj.py`).
