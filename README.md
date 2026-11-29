# 餐廳線上預約與候位管理系統 — 設計文件(設計階段 How)

本文件說明系統在「解決方案領域」如何實作:技術堆疊為 **Python 3 + Flask(後端)、HTML/CSS/JavaScript(前端)、SQLite(關聯式資料庫)**。
內容分為三部分:01 結構設計、02 介面設計、03 資料庫設計。每一節最後都列出「對應程式碼」,方便對照實作。

> 圖表使用 Mermaid 語法。在 Kiro / VS Code 的 Markdown 預覽或 GitHub 上會直接顯示成圖。

---

## 系統架構總覽

```mermaid
flowchart LR
    subgraph 前端[前端 展示層 static/]
        P1[顧客頁面<br>index / restaurants / restaurant<br>reserve / my / login]
        P2[管理後台<br>admin / admin_queue / admin_restaurants]
        JS[common.js<br>api() 呼叫、esc() 防 XSS、toast() 提示]
    end
    subgraph 後端[後端 app.py]
        C[路由控制層<br>/api/... 驗證輸入、檢查權限]
        L[業務規則<br>名額計算、候位順序、狀態轉換]
        D[資料存取層<br>get_db()、參數化 SQL、交易]
    end
    DB[(SQLite<br>restaurant.db)]
    P1 & P2 --> JS -- "HTTP + JSON<br>Session Cookie" --> C --> L --> D -- SQL --> DB
```

| 層 | 負責 | 檔案 |
|---|---|---|
| 展示層 | 畫面、表單、前端驗證、錯誤提示 | `static/*.html`、`static/js/common.js`、`static/css/style.css` |
| 控制層 | 接收請求、驗證輸入、檢查登入與角色 | `app.py` 的 `@app.get/post/put/delete` 函式、`login_required` |
| 業務規則 | 名額判斷、候位順序、可取消條件 | `app.py` 的 `used_seats()`、`create_reservation()`、`join_queue()` |
| 資料存取層 | 連線管理、SQL、交易 | `app.py` 的 `get_db()`、`close_db()`、`init_db()` |
| 資料庫 | 永久儲存 | `schema.sql`、`restaurant.db` |

---

# 01 結構設計(Structural Design)

## 1.1 設計類別圖

分析階段只有「使用者、餐廳、訂位、候位」四個概念。設計階段補上資料型別、方法簽章、可視性與關係種類。

可視性符號:`+` public(公開)、`-` private(私有,只有類別自己可用)、`#` protected(類別與子類別可用)。
方法後加 `$` 代表靜態方法(屬於類別,不需要先建立物件)。

```mermaid
classDiagram
    direction LR

    class User {
        <<abstract>>
        -id: int
        -name: str
        -email: str
        -passwordHash: str
        -phone: str
        #role: Role
        +login(email: str, password: str)$ User
        +logout() void
        +getProfile() dict
        #setPassword(plain: str) void
        #checkPassword(plain: str) bool
    }

    class Customer {
        +register(name: str, email: str, password: str, phone: str)$ Customer
        +makeReservation(restaurant: Restaurant, date: date, time: str, partySize: int, contactName: str, contactPhone: str) Reservation
        +cancelReservation(reservationId: int) void
        +joinQueue(restaurant: Restaurant, partySize: int) QueueEntry
        +cancelQueue(queueId: int) void
        +getMyReservations() List~Reservation~
        +getMyQueue() List~QueueEntry~
    }

    class Admin {
        +createRestaurant(data: dict) Restaurant
        +updateRestaurant(id: int, data: dict) void
        +deleteRestaurant(id: int) void
        +listReservations(date: date, restaurantId: int, status: ReservationStatus) List~Reservation~
        +updateReservationStatus(id: int, status: ReservationStatus) void
        +listQueue(restaurantId: int, status: QueueStatus) List~QueueEntry~
        +updateQueueStatus(id: int, status: QueueStatus) void
        +getStatistics() dict
    }

    class Restaurant {
        -id: int
        -name: str
        -description: str
        -address: str
        -phone: str
        -openHours: str
        -category: str
        -imageUrl: str
        -capacity: int
        +search(keyword: str, category: str)$ List~Restaurant~
        +getTimeSlots(date: date) List~TimeSlot~
        +remainingSeats(date: date, time: str) int
        +isAvailable(date: date, time: str, partySize: int) bool
        +nextQueuePosition() int
        +hasRecords() bool
    }

    class TimeSlot {
        -time: str
        -remaining: int
        -past: bool
        +isBookable(partySize: int) bool
    }

    class Reservation {
        -id: int
        -date: date
        -time: str
        -partySize: int
        -contactName: str
        -contactPhone: str
        -status: ReservationStatus
        -createdAt: datetime
        +cancel() void
        +confirm() void
        +complete() void
        +canCancel() bool
    }

    class QueueEntry {
        -id: int
        -partySize: int
        -joinedAt: datetime
        -position: int
        -status: QueueStatus
        +notify() void
        +seat() void
        +cancel() void
        +groupsAhead() int
    }

    class Role {
        <<enumeration>>
        customer
        admin
    }
    class ReservationStatus {
        <<enumeration>>
        待確認
        已確認
        已取消
        已完成
    }
    class QueueStatus {
        <<enumeration>>
        候位中
        已通知
        已入座
        已取消
    }

    User <|-- Customer : 泛化
    User <|-- Admin : 泛化
    Customer "1" --> "0..*" Reservation : 建立
    Customer "1" --> "0..*" QueueEntry : 加入
    Admin "1" --> "0..*" Restaurant : 管理
    Restaurant "1" o-- "0..*" Reservation : 聚合
    Restaurant "1" o-- "0..*" QueueEntry : 聚合
    Restaurant "1" *-- "20" TimeSlot : 組合
    User ..> Role
    Reservation ..> ReservationStatus
    QueueEntry ..> QueueStatus
    Admin ..> Reservation : 修改狀態
    Admin ..> QueueEntry : 修改狀態
```

## 1.2 關係說明

| 關係 | 類別 | 符號 | 為什麼選這種關係 |
|---|---|---|---|
| **泛化**(Generalization) | `User` ← `Customer`、`Admin` | 空心三角箭頭 | 兩種角色共用姓名、信箱、密碼、登入與登出。差異只在可以做的事,所以抽出抽象父類別 `User`。 |
| **關聯**(Association) | `Customer` → `Reservation`、`Customer` → `QueueEntry` | 實線箭頭 | 顧客「建立」訂位。兩者是平等的物件,各自有生命週期,沒有整體與部分的關係。 |
| **關聯** | `Admin` → `Restaurant` | 實線箭頭 | 管理員「管理」餐廳。本系統中一位管理員可管理全部餐廳。 |
| **聚合**(Aggregation) | `Restaurant` ◇— `Reservation`、`QueueEntry` | 空心菱形 | 餐廳的訂位簿由訂位紀錄組成,屬於整體與部分。但刪除餐廳**不會**連帶刪除訂位;系統規定有紀錄的餐廳不能刪除,以保留歷史資料。部分不隨整體消滅,所以是聚合而不是組合。 |
| **組合**(Composition) | `Restaurant` ◆— `TimeSlot` | 實心菱形 | 時段是依餐廳的 `capacity` 和已訂人數**即時算出**,離開那間餐廳就沒有意義,也不另外存進資料庫。部分的生命週期完全由整體決定,所以是組合。 |
| **相依**(Dependency) | `Reservation` ⇢ `ReservationStatus` 等 | 虛線箭頭 | 只是使用列舉型別當屬性型別,或在方法中暫時使用對方。 |

**可視性的設計理由**
- 所有屬性都是 `-` private,外部只能透過方法改變狀態。例如訂位狀態只能經由 `cancel()`、`confirm()` 改變,不能直接把 `status` 改成任意字串。
- `checkPassword()` 和 `setPassword()` 是 `#` protected。只有 `User` 和它的子類別會處理密碼,外部不應該碰到密碼。
- `role` 是 `#` protected,子類別需要用它判斷權限。

## 1.3 狀態轉換規則

```mermaid
stateDiagram-v2
    direction LR
    state 訂位 {
        [*] --> 待確認 : makeReservation()
        待確認 --> 已確認 : confirm()
        待確認 --> 已取消 : cancel()
        已確認 --> 已取消 : cancel()
        已確認 --> 已完成 : complete()
    }
```

```mermaid
stateDiagram-v2
    direction LR
    state 候位 {
        [*] --> 候位中 : joinQueue()
        候位中 --> 已通知 : notify()
        已通知 --> 已入座 : seat()
        候位中 --> 已取消 : cancel()
        已通知 --> 已取消 : cancel()
    }
```

- 顧客只能取消「待確認」或「已確認」的訂位,以及「候位中」或「已通知」的候位。這條規則在後端強制執行。
- 管理員可以用下拉選單把狀態改成任何合法值(例如把誤按的「已取消」改回來)。後端只檢查狀態值是否合法,不限制轉換方向。這是為了讓管理員能更正錯誤,上圖是正常流程。

## 1.4 類別方法與程式碼對照

目前程式採用 Flask 常見的「函式路由」寫法,沒有把每個類別寫成 Python class。類別圖是設計模型,下表說明每個方法實際由哪段程式完成。

| 類別方法 | API | `app.py` 函式 |
|---|---|---|
| `User.login()` | `POST /api/login` | `login()` |
| `User.logout()` | `POST /api/logout` | `logout()` |
| `User.getProfile()` | `GET /api/me` | `me()` |
| `User.setPassword()` / `checkPassword()` | (內部) | `generate_password_hash()` / `check_password_hash()` |
| `Customer.register()` | `POST /api/register` | `register()` |
| `Customer.makeReservation()` | `POST /api/reservations` | `create_reservation()` |
| `Customer.cancelReservation()` | `POST /api/reservations/<id>/cancel` | `cancel_reservation()` |
| `Customer.joinQueue()` | `POST /api/queue` | `join_queue()` |
| `Customer.cancelQueue()` | `POST /api/queue/<id>/cancel` | `cancel_queue()` |
| `Customer.getMyReservations()` | `GET /api/reservations/mine` | `my_reservations()` |
| `Customer.getMyQueue()` | `GET /api/queue/mine` | `my_queue()` |
| `Admin.createRestaurant()` | `POST /api/restaurants` | `create_restaurant()` |
| `Admin.updateRestaurant()` | `PUT /api/restaurants/<id>` | `update_restaurant()` |
| `Admin.deleteRestaurant()` | `DELETE /api/restaurants/<id>` | `delete_restaurant()` |
| `Admin.listReservations()` | `GET /api/admin/reservations` | `admin_reservations()` |
| `Admin.updateReservationStatus()` | `PUT /api/admin/reservations/<id>` | `admin_update_reservation()` |
| `Admin.listQueue()` | `GET /api/admin/queue` | `admin_queue()` |
| `Admin.updateQueueStatus()` | `PUT /api/admin/queue/<id>` | `admin_update_queue()` |
| `Admin.getStatistics()` | `GET /api/admin/stats` | `admin_stats()` |
| `Restaurant.search()` | `GET /api/restaurants?q=&category=` | `list_restaurants()` |
| `Restaurant.getTimeSlots()` | `GET /api/restaurants/<id>/availability?date=` | `availability()` |
| `Restaurant.remainingSeats()` | (內部) | `capacity - used_seats()` |
| `Restaurant.nextQueuePosition()` | (內部) | `join_queue()` 中的 `MAX(position)+1` |
| `Restaurant.hasRecords()` | (內部) | `delete_restaurant()` 中的計數查詢 |
| `QueueEntry.groupsAhead()` | (內部) | `my_queue()` 中的 `ahead` 子查詢 |
| 角色檢查 | (所有需登入的 API) | `login_required(admin=...)` 裝飾器 |

## 1.5 循序圖:顧客送出訂位

```mermaid
sequenceDiagram
    actor C as 顧客
    participant P as reserve.html
    participant A as app.py
    participant DB as SQLite

    C->>P: 選日期、人數
    P->>A: GET /api/restaurants/{id}/availability?date=
    A->>DB: SELECT capacity、SUM(party_size)
    A-->>P: 各時段剩餘名額
    C->>P: 選時段、填姓名電話、送出
    P->>P: 前端驗證(必填、電話格式)
    P->>A: POST /api/reservations (JSON)
    A->>A: 檢查登入、驗證欄位
    A->>DB: BEGIN IMMEDIATE(鎖定寫入)
    A->>DB: 查詢剩餘名額
    alt 名額足夠
        A->>DB: INSERT reservations(狀態 待確認)
        A->>DB: COMMIT
        A-->>P: 201 訂位成功
        P-->>C: 顯示成功,跳到我的訂位
    else 名額不足
        A->>DB: ROLLBACK
        A-->>P: 409 {full: true, remaining}
        P-->>C: 顯示「改為加入候位」
        C->>P: 按加入候位
        P->>A: POST /api/queue
        A->>DB: INSERT queue(position = 最大值 + 1)
        A-->>P: 201 {position}
    end
```

---

# 02 介面設計(Interface Design)

## 2.1 設計原則

| 原則 | 做法 |
|---|---|
| 美食風格 | 主色橘紅 `#d9480f`、背景米白 `#fff8f1`,餐廳以大圖卡片呈現 |
| 一致性 | 所有頁面共用導覽列、按鈕、表格、狀態標籤樣式(`style.css`) |
| 狀態辨識 | 每種狀態固定一個顏色:待確認、候位中為橘色;已確認、已通知為藍色;已完成、已入座為綠色;已取消為灰色 |
| 防呆 | 已過時段不能選;取消與刪除要先確認;不能取消的紀錄不顯示取消按鈕 |
| 響應式 | 卡片用 CSS Grid 自動換行;寬度 760px 以下詳細頁改為單欄;表格可左右捲動 |

## 2.2 導航選單(依角色變化)

導覽列由 `common.js` 的 `initNav()` 依登入狀態產生:

| 身分 | 導覽列項目 |
|---|---|
| 未登入 | 🍴 美味訂位(首頁)、餐廳列表、登入 / 註冊 |
| 顧客 | 🍴 美味訂位、餐廳列表、我的訂位、(姓名)、登出 |
| 管理員 | 🍴 美味訂位、餐廳列表、管理後台、(姓名)、登出 |

管理後台內另有分頁按鈕:訂位管理、候位管理、餐廳管理(`adminSubnav()`)。

## 2.3 網站地圖與操作動線

```mermaid
flowchart TD
    H[首頁 index.html<br>搜尋欄、分類、推薦餐廳] --> L[餐廳列表 restaurants.html<br>名稱搜尋、分類篩選]
    H --> D
    L --> D[餐廳詳細 restaurant.html<br>照片、地址、營業時間、介紹]
    D -->|立即訂位| R{已登入?}
    R -->|否| LG[登入 / 註冊 login.html] -->|登入後回原頁| RS
    R -->|是| RS[線上訂位 reserve.html<br>日期、人數、時段、姓名電話]
    RS -->|有名額| M[我的訂位 my.html<br>訂位紀錄、候位紀錄、取消]
    RS -->|額滿| Q[加入候位] --> M

    LG -->|管理員| A1[訂位管理 admin.html<br>統計、篩選、確認、改狀態]
    A1 <--> A2[候位管理 admin_queue.html<br>順序、通知、入座]
    A1 <--> A3[餐廳管理 admin_restaurants.html<br>新增、編輯、刪除]
```

**主要動線一:顧客訂位**:首頁 → 搜尋或點分類 → 餐廳卡片 → 詳細頁「立即訂位」→ 選日期、人數、時段 → 送出 → 我的訂位。
**主要動線二:額滿改候位**:送出後收到「名額不足」→ 橘色提示框 → 「改為加入候位」→ 我的訂位(顯示候位順序和前面還有幾組)。
**主要動線三:管理員處理訂位**:登入 → 訂位管理(預設顯示全部)→ 篩選日期 → 按「確認」或用下拉選單改狀態 → 統計數字即時更新。

## 2.4 輸入表單規格

前端驗證是為了即時提示,後端驗證才是最終把關。即使有人繞過網頁直接呼叫 API,後端仍會擋下不合格的資料。

**註冊表單(login.html)**

| 欄位 | 型態 | 必填 | 規則 | 後端錯誤訊息 |
|---|---|---|---|---|
| 姓名 | text | ✔ | 最多 50 字 | 請輸入姓名 |
| 電子郵件 | email | ✔ | 格式 `x@y.z`,不可重複 | 電子郵件格式不正確 / 此電子郵件已被註冊 |
| 聯絡電話 | tel | | 8~20 個數字、`+ - ( )` 或空白 | 電話格式不正確 |
| 密碼 | password | ✔ | 至少 6 字元 | 密碼至少需 6 個字元 |

**訂位表單(reserve.html)**

| 欄位 | 型態 | 必填 | 規則 | 後端錯誤訊息 |
|---|---|---|---|---|
| 用餐日期 | date | ✔ | 不可早於今天 | 不能預約過去的日期 |
| 用餐人數 | select | ✔ | 1~20 人 | 用餐人數需為 1~20 人 |
| 用餐時間 | 時段按鈕 | ✔ | 11:00~20:30 每 30 分鐘;今天已過的時段不能選 | 請選擇有效的用餐時間 / 此時段已過 |
| 訂位者姓名 | text | ✔ | 最多 50 字,預填會員姓名 | 請輸入訂位者姓名 |
| 聯絡電話 | tel | ✔ | 同上電話規則,預填會員電話 | 請輸入正確的聯絡電話 |

**餐廳表單(admin_restaurants.html)**

| 欄位 | 必填 | 規則 |
|---|---|---|
| 名稱、地址、類型 | ✔ | 類型可從清單選,也可輸入新類型 |
| 每時段可接待人數 | ✔ | 1~1000 的整數 |
| 照片網址 | | 需以 `http://` 或 `https://` 開頭 |
| 電話、營業時間、介紹 | | 長度限制 20 / 100 / 1000 字 |

## 2.5 輸出畫面

| 頁面 | 輸出內容 |
|---|---|
| 首頁、列表 | 餐廳卡片:照片(失效時顯示 🍽️)、名稱、類型標籤、地址、營業時間;列表頁另顯示「共 N 間餐廳」 |
| 訂位頁 | 時段按鈕顯示「剩 N 位」、「額滿」或「已過」 |
| 我的訂位 | 訂位表格(餐廳、日期、時間、人數、狀態);候位表格(順序、前面還有幾組、狀態) |
| 管理後台 | 統計卡片:今日訂位、待確認訂位、候位中、餐廳數;訂位與候位列表 |

## 2.6 訊息提示與異常回饋機制

所有 API 錯誤都以 `{"error": "中文訊息"}` 回傳。前端 `api()` 把它轉成 `Error`,再由 `toast()` 在畫面上方顯示 3.5 秒。成功為綠色,錯誤為紅色。

| 情況 | HTTP 狀態碼 | 使用者看到的回饋 |
|---|---|---|
| 操作成功 | 200 / 201 | 綠色提示,例如「訂位成功,等待餐廳確認」、「已加入候位,你的順序是第 N 號」 |
| 輸入不合格 | 400 | 紅色提示,顯示具體原因(見 2.4 各表) |
| 未登入 | 401 | 需登入的頁面直接導到登入頁,登入後回到原頁 |
| 帳號或密碼錯誤 | 401 | 「電子郵件或密碼錯誤」(不透露是哪一項錯,避免被拿來試探帳號) |
| 權限不足 | 403 | 「需要管理員權限」,1.2 秒後回首頁 |
| 資料不存在 | 404 | 「找不到餐廳」、「找不到訂位」等 |
| 時段額滿 | 409 | 橘色提示框:「這個時段名額不足」,附「改為加入候位」按鈕 |
| 重複資料 | 409 | 「此電子郵件已被註冊」、「你已在此餐廳的候位名單中」 |
| 刪除受限 | 409 | 「此餐廳已有訂位或候位紀錄,無法刪除」 |
| 伺服器錯誤 | 500 | 「伺服器發生錯誤,請稍後再試」 |
| 網路中斷 | (無回應) | 「無法連線到伺服器」 |
| 沒有資料 | 200(空清單) | 灰字提示,例如「還沒有訂位紀錄。去找餐廳」、「找不到符合的餐廳」 |

**防止重複送出**:訂位按鈕送出期間會停用,收到回應後才恢復。
**防止誤刪**:取消訂位、取消候位、刪除餐廳都會先跳出確認視窗。
**防止 XSS**:所有顯示在畫面上的資料都先經過 `esc()` 跳脫,即使有人把姓名填成 `<script>`,也只會顯示成文字。

---

# 03 資料庫設計(Database Design)

## 3.1 物件模型對應到關聯式資料表

本系統選用關聯式資料庫(RDBMS)SQLite。選擇理由:訂位與候位資料之間有明確的關聯和一致性需求(名額不能超賣、訂位必須對應真實的會員與餐廳),適合用外鍵和交易保證;SQLite 是單一檔案,不需安裝伺服器,適合課程專案。

| 類別 | 對應方式 | 資料表 |
|---|---|---|
| `User`、`Customer`、`Admin` | **單一資料表繼承**:父類別與子類別放在同一張表,用 `role` 欄位區分 | `users` |
| `Restaurant` | 一個類別一張表 | `restaurants` |
| `Reservation` | 一個類別一張表;與 `Customer`、`Restaurant` 的關係變成兩個外鍵 | `reservations` |
| `QueueEntry` | 一個類別一張表;同上 | `queue` |
| `TimeSlot` | **不存**。組合關係的部分,每次查詢時由 `capacity` 和已訂人數算出 | (無) |
| `Role`、`ReservationStatus`、`QueueStatus` | 列舉 → 欄位加 `CHECK` 限制合法值 | (欄位限制) |

**為什麼泛化用單一資料表**:`Customer` 和 `Admin` 沒有各自獨有的欄位,只差在權限。拆成兩張表只會讓登入時要查兩個地方,沒有好處。

## 3.2 實體關聯圖(ER 圖)

```mermaid
erDiagram
    users ||--o{ reservations : "建立"
    users ||--o{ queue : "加入"
    restaurants ||--o{ reservations : "接受"
    restaurants ||--o{ queue : "擁有"

    users {
        INTEGER id PK
        TEXT name "NOT NULL"
        TEXT email UK "NOT NULL"
        TEXT password_hash "NOT NULL"
        TEXT phone
        TEXT role "customer 或 admin"
    }
    restaurants {
        INTEGER id PK
        TEXT name "NOT NULL"
        TEXT description
        TEXT address "NOT NULL"
        TEXT phone
        TEXT open_hours
        TEXT category "NOT NULL"
        TEXT image_url
        INTEGER capacity "大於 0"
    }
    reservations {
        INTEGER id PK
        INTEGER user_id FK
        INTEGER restaurant_id FK
        TEXT date "YYYY-MM-DD"
        TEXT time "HH:MM"
        INTEGER party_size "大於 0"
        TEXT contact_name "NOT NULL"
        TEXT contact_phone "NOT NULL"
        TEXT status "4 種狀態"
        TEXT created_at
    }
    queue {
        INTEGER id PK
        INTEGER user_id FK
        INTEGER restaurant_id FK
        INTEGER party_size "大於 0"
        TEXT joined_at
        INTEGER position "候位順序"
        TEXT status "4 種狀態"
    }
```

## 3.3 資料表規格

**users(使用者)**

| 欄位 | 型別 | 限制 | 說明 |
|---|---|---|---|
| id | INTEGER | **PK**、AUTOINCREMENT | 使用者編號 |
| name | TEXT | NOT NULL | 姓名 |
| email | TEXT | NOT NULL、**UNIQUE** | 電子郵件,登入帳號 |
| password_hash | TEXT | NOT NULL | 密碼雜湊值(werkzeug 預設的 scrypt 演算法,含隨機鹽值),**不存明碼** |
| phone | TEXT | | 聯絡電話 |
| role | TEXT | NOT NULL、預設 `customer`、CHECK IN (`customer`,`admin`) | 使用者角色 |

**restaurants(餐廳)**

| 欄位 | 型別 | 限制 | 說明 |
|---|---|---|---|
| id | INTEGER | **PK**、AUTOINCREMENT | 餐廳編號 |
| name | TEXT | NOT NULL | 餐廳名稱 |
| description | TEXT | | 餐廳介紹 |
| address | TEXT | NOT NULL | 地址 |
| phone | TEXT | | 聯絡電話 |
| open_hours | TEXT | | 營業時間(顯示用文字,例如 `11:00-21:00`) |
| category | TEXT | NOT NULL | 餐廳類型 |
| image_url | TEXT | | 照片網址 |
| capacity | INTEGER | NOT NULL、預設 20、CHECK > 0 | 每個時段可接待總人數(設計階段新增,用來判斷是否額滿) |

**reservations(訂位)**

| 欄位 | 型別 | 限制 | 說明 |
|---|---|---|---|
| id | INTEGER | **PK**、AUTOINCREMENT | 訂位編號 |
| user_id | INTEGER | NOT NULL、**FK → users.id** | 建立訂位的會員 |
| restaurant_id | INTEGER | NOT NULL、**FK → restaurants.id** | 訂位的餐廳 |
| date | TEXT | NOT NULL | 訂位日期 `YYYY-MM-DD` |
| time | TEXT | NOT NULL | 訂位時間 `HH:MM` |
| party_size | INTEGER | NOT NULL、CHECK > 0 | 用餐人數 |
| contact_name | TEXT | NOT NULL | 訂位者姓名 |
| contact_phone | TEXT | NOT NULL | 聯絡電話 |
| status | TEXT | NOT NULL、預設 `待確認`、CHECK 4 種 | 訂位狀態 |
| created_at | TEXT | NOT NULL、預設現在時間 | 建立時間 |

**queue(候位)**

| 欄位 | 型別 | 限制 | 說明 |
|---|---|---|---|
| id | INTEGER | **PK**、AUTOINCREMENT | 候位編號 |
| user_id | INTEGER | NOT NULL、**FK → users.id** | 候位的會員 |
| restaurant_id | INTEGER | NOT NULL、**FK → restaurants.id** | 候位的餐廳 |
| party_size | INTEGER | NOT NULL、CHECK > 0 | 候位人數 |
| joined_at | TEXT | NOT NULL、預設現在時間 | 候位時間 |
| position | INTEGER | NOT NULL | 候位順序,同一餐廳內遞增 |
| status | TEXT | NOT NULL、預設 `候位中`、CHECK 4 種 | 候位狀態 |

SQLite 沒有獨立的 DATE / TIME 型別。日期和時間存成固定格式的文字(`YYYY-MM-DD`、`HH:MM`),這種格式用字串比較就能正確排序和比大小。

**索引**

| 索引 | 欄位 | 用途 |
|---|---|---|
| `idx_res_slot` | reservations(restaurant_id, date, time) | 計算某時段已訂人數,每次訂位都會用到 |
| `idx_res_user` | reservations(user_id) | 我的訂位查詢 |
| `idx_queue_rest` | queue(restaurant_id, position) | 依順序列出候位名單、計算下一個順序號 |

## 3.4 正規化

| 正規化 | 要求 | 本系統的檢查 |
|---|---|---|
| **第一正規化 1NF** | 每個欄位只存單一值,沒有重複群組 | 每個欄位都是單一值。電話、狀態各一個值;一筆訂位只對應一個時段。`open_hours` 是一段顯示用文字,系統不會拆開它做查詢,所以視為單一值。 |
| **第二正規化 2NF** | 符合 1NF,且非鍵欄位完全相依於整個主鍵 | 四張表的主鍵都是單一欄位 `id`,不可能有「只相依於部分主鍵」的情況。 |
| **第三正規化 3NF** | 符合 2NF,且非鍵欄位之間沒有遞移相依 | 訂位表只存 `restaurant_id`,不存餐廳名稱或地址,需要時用 JOIN 取得,所以餐廳改名後所有訂位自動顯示新名稱。會員姓名也只存在 users。 |

**刻意的設計決定**
- `reservations.contact_name`、`contact_phone` 看起來和 `users.name`、`phone` 重複,但它們是**訂位當下**填寫的聯絡人,可能幫家人訂位,也不應該因為會員日後改資料而改變。它們相依於這筆訂位,不是相依於會員,所以不違反 3NF。
- **剩餘名額不存進資料庫**。每次查詢時用 `capacity - SUM(party_size)` 算出。如果另外存一個「剩餘名額」欄位,每次訂位、取消、改狀態都要同步更新,很容易出現資料不一致(更新異常)。
- **「前面還有幾組」不存**,查詢時計算,理由同上。
- `queue.position` 有存。它記錄加入的先後,一旦決定就不會改變,不屬於可推導的資料。有人取消或入座時不重新編號,順序仍然正確。

## 3.5 主鍵與外鍵的完整性規則

| 規則 | 實作 | 效果 |
|---|---|---|
| 實體完整性 | 每張表 `id INTEGER PRIMARY KEY AUTOINCREMENT` | 每筆資料有唯一編號,由資料庫自動產生 |
| 參考完整性 | 4 個外鍵,並在每次連線執行 `PRAGMA foreign_keys = ON` | 不能寫入不存在的會員或餐廳的訂位 |
| 刪除限制 | 外鍵採預設的 NO ACTION(效果等同限制刪除),另外 `delete_restaurant()` 先檢查紀錄數 | 有訂位或候位紀錄的餐廳不能刪除,回傳 409 |
| 唯一性 | `users.email UNIQUE` | 同一信箱不能註冊兩次 |
| 值域限制 | `CHECK` 限制 role、status、capacity、party_size | 就算程式有錯,資料庫也不接受非法狀態或 0 人 |

## 3.6 資料存取層與持久化策略

| 項目 | 做法 | 程式位置 |
|---|---|---|
| 建立資料庫 | 執行 `schema.sql`,所有語句用 `CREATE TABLE IF NOT EXISTS`,重複執行不會破壞資料 | `init_db()` |
| 測試資料 | 只在資料表為空時寫入,重複執行不會重複新增 | `seed.py` |
| 連線管理 | 每個 HTTP 請求開一條連線,存在 Flask 的 `g`,請求結束時自動關閉 | `get_db()`、`close_db()` |
| 查詢結果 | `sqlite3.Row` 讓欄位可以用名稱取值,再轉成 dict 回傳 JSON | `rows()` |
| 防 SQL 注入 | 所有 SQL 使用 `?` 參數,不把使用者輸入直接接進 SQL 字串 | 全部 SQL |
| 交易控制 | 訂位與加入候位使用 `BEGIN IMMEDIATE` … `COMMIT`,失敗時 `ROLLBACK` | `create_reservation()`、`join_queue()` |
| 一般寫入 | 單一語句的新增、修改,自動提交 | 其他 API |
| 密碼保存 | 只存雜湊值,登入時比對雜湊 | `register()`、`login()` |

**為什麼訂位需要交易**:如果某時段只剩 2 位,兩個顧客同時送出 2 人訂位,沒有鎖定的話,兩邊都會先查到「剩 2 位」,然後都寫入,結果超賣。`BEGIN IMMEDIATE` 讓第二個請求等第一個完成,第二個再查時就會看到「剩 0 位」並收到額滿回應。候位的順序號也是同樣的道理,避免兩人拿到同一個號碼。

## 3.7 功能與資料流對照

| 功能 | 讀取 | 寫入 |
|---|---|---|
| 註冊 | users(檢查信箱) | INSERT users |
| 登入 | users | (Session Cookie,不寫資料庫) |
| 搜尋與篩選餐廳 | restaurants(`name LIKE`、`category =`) | |
| 查詢時段名額 | restaurants.capacity、reservations | |
| 訂位 | restaurants、reservations | INSERT reservations |
| 加入候位 | restaurants、queue | INSERT queue |
| 我的訂位與候位 | reservations / queue JOIN restaurants,條件 `user_id = 自己` | |
| 取消 | reservations / queue | UPDATE status = 已取消 |
| 管理員餐廳管理 | restaurants | INSERT / UPDATE / DELETE restaurants |
| 管理員改狀態 | reservations / queue | UPDATE status |
| 後台統計 | 4 張表的 COUNT | |
