# Radio Projektów — plan

## Co ma robić
Stacja w AmbiRadio, która na bieżąco opowiada:
1. w jakim projekcie pracujemy,
2. co zrobiliśmy,
3. jakie kroki są kolejne,
4. co jest zablokowane.

Tekst generowany przez LLM (tylko propozycja, nigdy nie modyfikuje stanu ani nie wykonuje operacji arytmetycznych sam — zgodnie z MLOps cascade z global.md), czytany przez TTS i emitowany jako segmento stacji.

## Dostarczanie do użytkownika
- Czeka w dedykowanej stacji radiowej (Classic i Orbita).
- Na żywo w nowej grupie na WhatsAppie (zakładam ją pod numerem z konta `hermes` — +48572045415): krótkie wiadomości tekstowe po każdej aktualizacji, nie tylko w grupie, ale też podpięte do czatu z Tobą.

## Jak to rozbijam na zadania
1. **Backend — stacja relacyjna** (`server/app/radio_projects.py`): endpointy `POST /radio-api/projects/station` (tworzy/aktualizuje stację z opisem i planem), `GET /radio-api/projects/station` (pobiera), `POST /radio-api/projects/log` (dodaje wpis do relacji). Używa `custom_radios.py` jako wzoru.
2. **LLM — tylko propozycja** (`server/app/radio_projects_llm.py`): z promptu + listy logów model zwraca JSON (co robimy, kroki kolejne, blokery). Żadnej modyfikacji DB/arytmetyki przez LLM.
3. **TTS** — wpis trafia do istniejącego TTS pipeline'a i jest emitowany jako segmento radiowe (wzorzec `pill_service.py`).
4. **Frontend** — przycisk w Orbicie/Classic otwiera stację; TTS odtwarza się z tła stacji.
5. **WhatsApp** — zakładam grupę pod numerem konta `hermes` (+48572045415) i dodaję Ciebie; po każdej aktualizacji relacji wysyłam skróconą wiadomość do grupy i do czatu z Tobą.
6. **Testy i deploy** — pytest + vitest, typecheck, build, deploy na borg (f179053 jest live).

Wymagam Twojego potwierdzenia przed założeniem grupy i wysłaniem jakiejkolwiek wiadomości do Twojego WhatsAppa. Stację i backend mogę zrobić bez tego.

**Pytanie:** Załóż grupę WhatsApp i dodaj mnie do niej? (Tak / Nie)
