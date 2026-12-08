# Контракт товарных документов 1.0.0

Схемы описывают обмен поступлениями, реализациями и перемещениями через `receipts`, `shipments`, `transfers` и ответные `*.exchange` (change `goods-document-exchange`). Построен на контракте счёта 1.0.0: заголовки, ключ, каталог кодов, разрешение ссылок по GUID.

Файлы:
- `headers.schema.json` — заголовки `receipt|shipment|transfer` + `.created|.updated`;
- `body.receipt.schema.json`, `body.receipt.portal.schema.json` — поступление, исходящее из 1С и входящее от портала;
- `body.shipment.schema.json`, `body.shipment.portal.schema.json` — реализация;
- `body.transfer.schema.json`, `body.transfer.portal.schema.json` — перемещение;
- `status-headers.schema.json`, `status-body.schema.json` — квитанции `*.exchange_started|completed|failed`.

Только товарные виды операций и товарные строки; услуги не передаются.

## Виды и направления

| Вид | Топик | Входящее (Corp → БП) | Исходящее (БП → Corp) |
| --- | --- | --- | --- |
| Поступление | `receipts` | `receipt.created`/`receipt.updated` | `receipt.created`/`receipt.updated` |
| Реализация | `shipments` | `shipment.created`/`shipment.updated` | `shipment.created`/`shipment.updated` |
| Перемещение | `transfers` | `transfer.created`/`transfer.updated` | `transfer.created`/`transfer.updated` |

Ответные квитанции — в `<топик>.exchange` с типом `<вид>.exchange_started|completed|failed`.

## Заголовки

Как у счёта 1.0.0: `sender`, `correlation-id`, `timestamp-ms`, `id`, `type`, `version`, `organization-id`. Документ маршрутизируется по `organization-id` (`1` — РФ, `5` — КЗ); без него оба контура отвечают `REQUIRED_HEADER_MISSING`. `timestamp-ms` принимается в секундах (10 цифр) и в миллисекундах (13 цифр). Тип — `<вид>.created|.updated`, например `shipment.updated`; написание с подчёркиванием (`shipment_updated`) не принимается.

## Тела

- **Поступление**: `uid`, `number`, `released_at`, `sum`, `is_marked_delete`, `contragent`, `organization`, `currency`, `storehouse`, необязательная `waybill {number, date}`, `products[]`. Образца в топике `receipts` нет (удалён по сроку хранения) — схема построена по design (решение 9) и **предварительна** до ответа портала (вопрос 1). После первого живого сообщения сверяется и правится.
- **Реализация**: `uid`, `number`, `released_at`, `sum`, `is_marked_delete`, `organization`, `storehouse`, `products[]`; ссылка на счёт — `invoice.uid`. Покупатель `contragent` во входящем от портала необязателен (берётся из счёта по `invoice.uid`), в исходящем из БП обязателен — в документе БП он есть всегда; необязательные `currency` (живые `shipments` портала её не передают), `responsible`, `powers_of_attorney {number, date, fio}`. `storehouse.uid` может быть `null` — тогда склад по умолчанию контура. Сверено с живыми `shipments` от 04.12.2026.
- **Перемещение**: `uid`, `released_at`, `is_marked_delete`, `organization`, `provider`, `receiver`, `products[]`; `status` обязателен во входящем от портала и необязателен в исходящем из БП (портального статуса у документа БП нет); необязательные `comment`, `responsible`. Номера нет — нумерация БП; `sum`/`currency` нет. Склады `provider`/`receiver` обязательны и ищутся по `uid`, `null` — `REQUIRED_FIELD_MISSING`. `status` — свободная строка (полный список и какие означают отгрузку — у портала, вопрос 6). Сверено с живыми `transfers` от 04.12.2026.

Строки `products[]` поступления и реализации: `uid` товара, `quantity`, `price`, `sum`, `sum_vat`, необязательный `vat_percent`; перемещения — только `uid` и `quantity`. Числа принимаются числом или строкой с числом (портал шлёт строки, 1С — числа). `unit` строк и `id` вложенных объектов 1С не использует и не переносит.

## Отличия от счёта 1.0.0

- Один вид вместо счёта — три вида (`receipt`, `shipment`, `transfer`); нет `*.soft_delete`: распроведение и пометка удаления не публикуются (E10).
- У реализации покупатель необязателен только во входящем теле портала (берётся из счёта по `invoice.uid`); в исходящем из БП `contragent` обязателен, как у счёта.
- У перемещения нет `number`, `sum`, `currency`; вместо `storehouse` — обязательные `provider`/`receiver` со складами, плюс `status` (во входящем обязателен, в исходящем необязателен) и `comment`.
- У поступления появляется необязательная `waybill` (накладная поставщика), у счёта её нет.
- Квитанции и каталог кодов — общие со счётом; `causation-id` ответа равен `id` исходного сообщения (E12).

## Открытые вопросы порталу

См. [вопросы-порталу](../../../../../openspec/changes/goods-document-exchange/вопросы-порталу.md): структура поступления (1), покупатель в реализации (2, подтверждение), история документов (3), документы бухгалтерии (4), статусы перемещения (5), квитанции Корпа (6), просьбы об `uid` складов и о строковом `unit`.

Правила:
- для `sender=corp` обязателен целый `id`; исходящий документ 1С идёт без `id`;
- признак «сумма включает НДС» вычисляется по суммам: `sum` равна сумме строк (НДС в цене) или сумме строк плюс `sum_vat` (НДС сверху), иначе `INVALID_FORMAT` по `sum`;
- `storehouse.uid` поступления и реализации может быть `null` — склад по умолчанию; пустой `provider.uid` или `receiver.uid` перемещения — `REQUIRED_FIELD_MISSING` по этому пути.

Проверка:

```text
python validate_fixtures.py
```

## Каталог кодов

| Код | Когда |
| --- | --- |
| `REQUIRED_FIELD_MISSING` | Нет обязательного поля или заголовка, например `uid` товара в строке или пустой склад перемещения |
| `REQUIRED_HEADER_MISSING` | Нет заголовка `organization-id` |
| `INVALID_FORMAT` | Поле в неверном формате, неизвестный `type` или суммы документа не сходятся |
| `UNSUPPORTED_VERSION` | Неподдерживаемая major-версия |
| `REFERENCE_NOT_FOUND` | Не найдены организация, контрагент, товар, склад, счёт-основание или ставка НДС |
| `DUPLICATE_CONFLICT` | Обновление документа, созданного в другой системе, с иным содержимым |
| `PERIOD_CLOSED` | Документ в закрытом периоде, не изменён |
| `POSTING_FAILED` | Проведение из Корпа отклонено (реализация, перемещение): документ записан без проведения, причина в тексте сообщения, путь `posting` |
| `DEPENDENCY_FAILED` | Исходящий документ: портал отклонил контрагента или товар |
| `INTERNAL_ERROR` | Технический сбой обработки |

## Путь JSON

Путь — имена через точку от корня тела, элементы массива в скобках: `products[0].uid`, `provider.uid`, `invoice.uid`, `currency.rcc`. Ошибка заголовка указывает имя заголовка: `organization-id`, `type`.
