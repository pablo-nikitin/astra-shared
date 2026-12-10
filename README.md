# astra-shared
Общий код и ресурсы Astra

## Модули

- `astra_shared.astro` (extra `astro`) — эфемериды JPL DE421 через Skyfield и
  расчёт натальной карты (планеты, ASC/MC, дома Плацида, средние лунный узел и
  Лилит). Каталог с `de421.bsp` передаётся в `Ephemeris(directory)`; если файла
  нет, Skyfield скачивает его при создании.
  - `natal_snapshot.calculate_chart_snapshot` — снимок натальной карты для
    `natal_charts.chart` (знаки, дома, аспекты, конфигурации, доминанты,
    управители); справочники и enum-ы — в `natal_reference`. Один код для
    мини-аппа и бота: карту, построенную ботом по ссылке с лендинга, читает
    мини-апп. `ENGINE_VERSION` поднимается при изменении расчёта.
  - `daily_horoscope` + `present_horoscope` — гороскоп на день по натальной
    карте: транзиты в местный полдень, сферы с оценкой 1–5, фон медленных
    планет и тексты из `horoscope_texts` (статичные шаблоны, без LLM). Правка
    шаблонов или правил — повод поднять `CONTENT_VERSION`.
  - `HOROSCOPE_DAY_UNLOCK_*` — цена и ключ ledger открытия полного дня, общие
    для бота и мини-аппа: день, открытый в одном канале, открыт и в другом.
  - `moon_phases` — фаза Луны на дни периода в часовом поясе пользователя
    (день главной фазы называется по ней, остальное — на местный полдень).
  - `MoonCalendar` + `present_day`/`present_personal`/`present_month` —
    лунный календарь на город (`Location`): знаки Луны и лунные сутки за день,
    восход/заход, Луна без курса, аспекты, события, стрижка и садоводство,
    персональный слой по натальной карте; тексты — `moon_calendar_texts`
    (статичные, правка — повод поднять `MOON_CALENDAR_CONTENT_VERSION`).
    Поиск событий (лунации, смены знаков, аспекты Луны, станции, затмения,
    восходы Луны) — методы `Ephemeris`.
- `astra_shared.tarot` (без extra) — колода Таро: 78 карт с кодами (`the-fool`,
  `wands-01`), названиями и статичными значениями (`meaning`, `advice`,
  `energy`) для прямого и перевёрнутого положения. Коды карт пишутся в
  `tarot_spreads.cards`; мини-апп берёт из колоды значения для расклада,
  бот — текст карты дня без LLM.
- `astra_shared.promo` (extra `db`) — цена натальной карты `NATAL_CHART_PRICE`
  (200 гемов) и подарки акций из `user_entitlements`: `active_entitlement`
  находит действующий подарок функции (`FEATURE_HOROSCOPE_DAY`,
  `FEATURE_DREAM_INTERPRETATION`), `use_entitlement_in_session` расходует
  поштучный. Выдаёт подарки бот (astra), платная функция мини-аппа до
  списания гемов проверяет подарок.
- `astra_shared.db.ledger` (extra `db`) — изменение `users.token` вместе с
  записью `token_transactions`. Баланс меняется атомарным
  `UPDATE ... SET token = token ± amount` (списание — только при достаточном
  балансе) в savepoint, поэтому параллельные операции не теряют друг друга.
  `credit_in_session`/`debit_in_session` работают в транзакции вызывающего
  кода и не коммитят, `credit`/`debit` коммитят сами. Повтор с тем же
  `(reason_type, reference_type, reference_id)` не меняет баланс. `amount`
  должен быть больше нуля.
- `astra_shared.referral` (extra `db`) — бонус 3 + 3 сообщения пригласившему и
  приглашённой за онбординг. `award_onboarding_bonus_in_session` работает в
  транзакции вызывающего кода, `award_onboarding_bonus` коммитит. Обе
  возвращают `OnboardingBonusResult` (начислено ли этим вызовом, новые
  балансы) или `None`, если бонус не положен.
- `astra_shared.gender` (extra `gender`) — пол по имени через pymorphy3:
  `gender_from_name` возвращает `female`/`male` или `None`, если имя не
  распознано или общее («Саша», «Женя», латиница). Сервисы вызывают её, когда
  сохраняют имя, а `users.gender` ещё не известен (`NULL` или `unknown`), и
  не вызывают, если пол прислан явно. Анализатор создаётся один раз на процесс.
- `astra_shared.geo` (без extra) — `city_display_name(name, region, country)`:
  название города из `cities` для показа, «Химки, Московская область, Россия».
  Регион, совпадающий с городом, не повторяется: «Москва, Россия». Один формат
  в мини-аппе, боте и astra-payment.
- `astra_shared.subscriptions` (без extra) — статусы подписок (`subscriptions`)
  и правило отмены, общее для astra-payment (отмена пользователем, неудачные
  продления) и внутреннего API astra (отмена из админки).
  `cancel_subscription` — отмена по запросу: только подписка в статусе
  `active` или `pending_activation` (иначе `False`, ничего не меняется);
  продление, уже отправленное в ЮKassa (`renewal_attempt.state = sending`),
  уходит на сверку (`mark_for_renewal_reconciliation`), остальные
  незавершённые попытки сбрасываются. `force_cancel` — отмена в любом статусе
  без учёта `renewal_attempt` (неудачные продления в astra-payment). Обе
  ставят `status = canceled`, причину, `canceled_at` (наивный UTC), обнуляют
  `next_charge_at` и не коммитят: строку подписки вызывающий код блокирует
  сам (`SELECT ... FOR UPDATE`). Причины `REASON_USER_REQUESTED` (сам
  пользователь) и `REASON_ADMIN_REQUESTED` (администратор); причины неудачных
  продлений остаются в astra-payment.
