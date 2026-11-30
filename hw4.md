
# 作業四：UML 系統設計

專題名稱：餐廳線上預約與候位管理系統

## 十七、UML 類別圖（Class Diagram）

```mermaid
classDiagram
    direction TB

    class User {
        +int user_id
        +String name
        +String email
        -String password_hash
        +String role
        +login()
        +logout()
    }

    class Customer {
        +register()
        +searchRestaurant()
        +makeReservation()
        +joinWaitlist()
        +viewRecords()
        +cancelReservation()
    }

    class Admin {
        +manageRestaurant()
        +manageReservation()
        +manageWaitlist()
        +viewStatistics()
    }

    class Restaurant {
        +int restaurant_id
        +String name
        +String address
        +String phone
        +String category
        +String description
        +getDetails()
        +updateInfo()
    }

    class TimeSlot {
        +int slot_id
        +int restaurant_id
        +Date date
        +Time time
        +int capacity
        +int availableSeats
        +checkAvailability()
        +updateCapacity()
    }

    class Reservation {
        +int reservation_id
        +int user_id
        +int slot_id
        +int party_size
        +String status
        +DateTime created_at
        +createReservation()
        +updateStatus()
        +cancelReservation()
    }

    class Waitlist {
        +int waitlist_id
        +int user_id
        +int slot_id
        +int party_size
        +String status
        +DateTime created_at
        +joinWaitlist()
        +updateStatus()
        +cancelWaitlist()
        +getQueuePosition()
    }

    User <|-- Customer
    User <|-- Admin

    Restaurant "1" -- "0..*" TimeSlot : 提供
    Customer "1" -- "0..*" Reservation : 預約
    Customer "1" -- "0..*" Waitlist : 候位
    TimeSlot "1" -- "0..*" Reservation : 包含
    TimeSlot "1" -- "0..*" Waitlist : 包含

    Admin ..> Restaurant : 管理
    Admin ..> Reservation : 管理
    Admin ..> Waitlist : 管理
```

## 十八、使用案例一：線上預約（UC-06）

### 18.1 循序圖（Sequence Diagram）

```mermaid
sequenceDiagram
    actor C as 顧客
    participant UI as 前端介面
    participant API as Flask 後端
    participant DB as SQLite 資料庫

    C->>UI: 選擇餐廳、日期、時間及人數
    UI->>API: 查詢可預約時段
    API->>DB: 查詢剩餘名額
    DB-->>API: 回傳時段資料
    API-->>UI: 回傳查詢結果
    UI-->>C: 顯示剩餘名額

    C->>UI: 確認並送出預約
    UI->>API: 提交預約資料
    API->>API: 驗證身分及資料

    alt 驗證成功
        API->>DB: 開始交易並再次確認剩餘名額
        DB-->>API: 回傳最新名額

        alt 名額充足
            API->>DB: 建立預約紀錄並更新名額

            alt 儲存成功
                API->>DB: 提交交易
                API-->>UI: 回傳預約成功
                UI-->>C: 顯示待確認狀態
            else 儲存失敗
                API->>DB: 回復交易
                API-->>UI: 回傳錯誤
                UI-->>C: 顯示預約失敗
            end

        else 名額不足
            API->>DB: 結束交易
            API-->>UI: 回傳名額不足
            UI-->>C: 提示加入候位或更換時段
        end

    else 驗證失敗
        API-->>UI: 回傳錯誤訊息
        UI-->>C: 提示登入或修正資料
    end
```

### 18.2 活動圖（Activity Diagram）

```mermaid
flowchart TD
    S((開始)) --> A[顧客進入系統]
    A --> B{是否已登入}

    B -->|否| C[登入系統]
    C --> B
    B -->|是| D[選擇餐廳]

    D --> E[選擇日期、時間及人數]
    E --> F[查詢剩餘名額]
    F --> G{名額是否充足}

    G -->|否| H[提示加入候位或更換時段]
    H --> T((結束))

    G -->|是| I[確認並送出預約]
    I --> J{資料是否正確}

    J -->|否| K[顯示錯誤訊息]
    K --> E

    J -->|是| L[開始交易並再次確認名額]
    L --> M{名額是否仍充足}

    M -->|否| N[結束交易]
    N --> H

    M -->|是| O[建立預約紀錄並更新名額]
    O --> P{儲存是否成功}

    P -->|是| Q[提交交易]
    Q --> R[顯示預約成功及待確認狀態]
    R --> T

    P -->|否| U[回復交易並顯示錯誤]
    U --> T
```

## 十九、使用案例二：加入候位（UC-07）

### 19.1 循序圖（Sequence Diagram）

```mermaid
sequenceDiagram
    actor C as 顧客
    participant UI as 前端介面
    participant API as Flask 後端
    participant DB as SQLite 資料庫

    C->>UI: 選擇餐廳及用餐時段
    UI->>API: 查詢剩餘名額
    API->>DB: 查詢時段資料
    DB-->>API: 回傳剩餘名額不足
    API-->>UI: 回傳查詢結果
    UI-->>C: 顯示加入候位選項

    C->>UI: 確認加入候位
    UI->>API: 提交候位申請
    API->>API: 驗證身分及候位資料

    alt 驗證成功
        API->>DB: 開始交易並查詢最新名額
        DB-->>API: 回傳最新名額

        alt 名額已充足
            API->>DB: 結束交易
            API-->>UI: 回傳可預約訊息
            UI-->>C: 提示進行線上預約

        else 名額不足
            API->>DB: 檢查是否重複候位
            DB-->>API: 回傳查詢結果

            alt 尚未加入候位
                API->>DB: 新增候位紀錄

                alt 儲存成功
                    API->>DB: 提交交易
                    API-->>UI: 回傳候位成功
                    UI-->>C: 顯示候位中狀態
                else 儲存失敗
                    API->>DB: 回復交易
                    API-->>UI: 回傳錯誤
                    UI-->>C: 顯示候位失敗
                end

            else 已加入候位
                API->>DB: 結束交易
                API-->>UI: 回傳重複候位訊息
                UI-->>C: 提示已加入候位
            end
        end

    else 驗證失敗
        API-->>UI: 回傳錯誤訊息
        UI-->>C: 提示登入或修正資料
    end
```

### 19.2 活動圖（Activity Diagram）

```mermaid
flowchart TD
    S((開始)) --> A[選擇餐廳及用餐時段]
    A --> B{是否已登入}

    B -->|否| C[登入系統]
    C --> B

    B -->|是| D[查詢剩餘名額]
    D --> E{名額是否不足}

    E -->|否| F[提示進行線上預約]
    F --> T((結束))

    E -->|是| G[顯示加入候位選項]
    G --> H[確認並送出候位申請]
    H --> I{資料是否正確}

    I -->|否| J[顯示錯誤訊息]
    J --> H

    I -->|是| K[開始交易並再次確認名額]
    K --> L{名額是否已充足}

    L -->|是| M[結束交易]
    M --> F

    L -->|否| N{是否已加入候位}

    N -->|是| O[結束交易並提示重複候位]
    O --> T

    N -->|否| P[建立候位紀錄]
    P --> Q{儲存是否成功}

    Q -->|是| R[提交交易]
    R --> U[顯示候位成功及候位中狀態]
    U --> T

    Q -->|否| V[回復交易並顯示錯誤]
    V --> T
```

## 二十、使用案例三：管理預約紀錄（UC-11）

### 20.1 循序圖（Sequence Diagram）

```mermaid
sequenceDiagram
    actor A as 管理者
    participant UI as 後台管理介面
    participant API as Flask 後端
    participant DB as SQLite 資料庫

    A->>UI: 進入預約管理頁面
    UI->>API: 請求預約紀錄
    API->>API: 驗證管理者權限

    alt 具有管理權限
        API->>DB: 查詢預約紀錄
        DB-->>API: 回傳預約資料
        API-->>UI: 回傳預約清單
        UI-->>A: 顯示預約紀錄

        A->>UI: 選擇預約並修改狀態
        UI->>API: 提交狀態更新請求
        API->>API: 再次驗證管理權限

        alt 具有操作權限
            API->>DB: 開始交易並查詢預約狀態
            DB-->>API: 回傳目前狀態

            alt 允許變更狀態
                API->>DB: 更新預約狀態

                opt 取消有效預約
                    API->>DB: 釋出預約占用名額
                end

                alt 更新成功
                    API->>DB: 提交交易
                    API-->>UI: 回傳更新成功
                    UI-->>A: 顯示最新預約狀態
                else 更新失敗
                    API->>DB: 回復交易
                    API-->>UI: 回傳錯誤訊息
                    UI-->>A: 顯示更新失敗
                end

            else 不允許變更狀態
                API->>DB: 結束交易
                API-->>UI: 回傳狀態錯誤
                UI-->>A: 顯示無法變更狀態
            end

        else 無操作權限
            API-->>UI: 拒絕更新
            UI-->>A: 顯示權限不足
        end

    else 無管理權限
        API-->>UI: 拒絕存取
        UI-->>A: 顯示權限不足
    end
```

### 20.2 活動圖（Activity Diagram）

```mermaid
flowchart TD
    S((開始)) --> A[進入後台管理系統]
    A --> B{是否具有管理權限}

    B -->|否| C[拒絕存取]
    C --> T((結束))

    B -->|是| D[進入預約管理頁面]
    D --> E[查詢預約紀錄]
    E --> F{是否有預約資料}

    F -->|否| G[顯示無預約紀錄]
    G --> T

    F -->|是| H[顯示預約清單]
    H --> I[選擇欲管理的預約]
    I --> J[修改預約狀態]
    J --> K[送出更新請求]

    K --> L{是否具有操作權限}
    L -->|否| C

    L -->|是| M[開始交易並查詢目前狀態]
    M --> N{是否允許變更狀態}

    N -->|否| O[結束交易並顯示錯誤]
    O --> H

    N -->|是| P[更新預約狀態]
    P --> Q{是否取消有效預約}

    Q -->|是| R[釋出預約占用名額]
    R --> U{資料更新是否成功}

    Q -->|否| U

    U -->|否| V[回復交易並顯示錯誤]
    V --> T

    U -->|是| W[提交交易]
    W --> X[顯示更新成功]
    X --> Y[重新載入預約清單]
    Y --> T
```

---

[返回專題首頁](README.md)

