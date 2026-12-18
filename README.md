# Hírlátó – automatikusan frissülő magyar hírportál

Háromóránként lekéri a nemzetközi hírportálok RSS-csatornáit (BBC, Guardian, Al Jazeera, NPR, DW, ScienceDaily),
a Claude kiválasztja a legfontosabb híreket, magyar összefoglalót ír, majd a GitHub Pages kiadja a statikus oldalt.

## Üzembe helyezés (kb. 5 perc)
1. Hozz létre egy GitHub-tárat (repository), és töltsd fel ide ezeket a fájlokat (main ág).
2. Settings → Secrets and variables → Actions → New repository secret: `ANTHROPIC_API_KEY` (console.anthropic.com).
3. Settings → Pages → Source: **GitHub Actions**.
4. Actions → „Hírlátó frissítés” → Run workflow. A cím: `https://<felhasználó>.github.io/<tár>/`.
5. Saját domain: Settings → Pages → Custom domain.

## Működés
- `feeds.json`: a hírcsatornák és rovatok. Új csatorna = új sor.
- `update.py`: gyűjtés → Claude-válogatás → ellenőrzés (csak a valós, lekért linkek kerülnek ki) → `site/index.html`.
- Ha egy futás hibázik, a legutóbbi sikeres oldal marad élesben.
- Modell: `CLAUDE_MODEL` környezeti változóval cserélhető. Költség: futásonként néhány ezer–tízezer bemeneti token.
- Helyi teszt API-kulcs nélkül: `python update.py --mock` (nem fordít, csak a feldolgozást és a megjelenítést próbálja).
