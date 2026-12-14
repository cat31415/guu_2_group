# Архитектура и модель данных

Квартал — учебная CRM для одного агентства. Общая база доступна сотрудникам с назначенной ролью. Интерфейс и время событий — русские, часовой пояс Europe/Moscow.

```mermaid
flowchart LR
    Browser[Браузер: HTML, CSS, JavaScript] --> Views[Django: представления и формы]
    Views --> Services[Сервисы: транзакции и правила]
    Services --> ORM[Django ORM]
    ORM --> DB[(PostgreSQL)]
    Views --> Files[Защищённая выдача фотографий]
    Browser --> OSM[OpenStreetMap: подложка карты]
```

```mermaid
erDiagram
    USER ||--o{ PROPERTY : responsible
    USER ||--o{ CLIENT : responsible
    USER ||--o{ APPOINTMENT : responsible
    USER ||--o{ DEAL : responsible
    USER ||--o{ INTERACTION : author
    PROPERTY ||--o{ PROPERTY_PHOTO : images
    CLIENT ||--o{ INTERACTION : history
    CLIENT ||--o{ APPOINTMENT : attends
    PROPERTY ||--o{ APPOINTMENT : shown
    CLIENT ||--o{ DEAL : buyer
    PROPERTY ||--o{ DEAL : sold
    PROPERTY { bigint id PK
      varchar title
      varchar address
      numeric latitude
      numeric longitude
      numeric area
      numeric price
      varchar status
      bigint agent_id FK
    }
    CLIENT { bigint id PK
      varchar name
      varchar phone
      varchar email
      text request
      numeric budget
      bigint agent_id FK
    }
    APPOINTMENT { bigint id PK
      bigint property_id FK
      bigint client_id FK
      bigint agent_id FK
      timestamptz starts_at
      timestamptz ends_at
      varchar kind
      varchar status
    }
    DEAL { bigint id PK
      bigint property_id FK
      bigint client_id FK
      bigint agent_id FK
      numeric amount
      numeric rate
      numeric commission_amount
      date date
      varchar status
    }
```

`AgencySettings` хранит настраиваемую начальную ставку. Каждая сделка хранит собственную ставку. `PropertyPhoto` содержит путь к файлу, бинарные изображения находятся в `media/`.

- Объект: в продаже, забронирован, продан, в архиве. Статус «Продан» выставляет завершение сделки.
- Клиент: новый, в работе, завершён. Его статус меняет сотрудник.
- Событие: показ или запланированная сделка; запланирован, проведён, отменён. Запланированная сделка в календаре — встреча, финансовый учёт ведётся отдельно.
- Сделка: подготовка, подписана, завершена, отменена. Только завершённые сделки входят в итоговую комиссию. Завершённая сделка доступна только для чтения.

Для интервалов используется правило `[начало, окончание)`: события 10:00–11:00 и 11:00–12:00 допустимы. Пересечение запланированных событий запрещено при совпадении сотрудника, клиента или объекта. Отменённые и проведённые события не резервируют время.

Сервисы блокируют строки ресурсов через `select_for_update()` внутри `transaction.atomic()`. Частичный уникальный индекс дополнительно запрещает две завершённые продажи одного объекта. Отрицательные суммы и некорректные интервалы ограничены на уровне БД. Формы проверяют контакты, координаты, диапазоны и файлы. Удаление справочников через интерфейс не предусмотрено: используется архив, внешние ключи сохраняют историю.

Комиссия: `Decimal(сумма) × Decimal(ставка) / 100`, округление `ROUND_HALF_UP` до 0,01 рубля. Налоги, расходы, распределение между агентами и взаиморасчёты не входят в это учебное правило. Например, 10 000 000,00 ₽ × 2,50 % = 250 000,00 ₽, а 1,00 ₽ × 0,50 % = 0,01 ₽ после округления.
