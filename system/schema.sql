CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  email TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL,
  phone TEXT,
  role TEXT NOT NULL DEFAULT 'customer' CHECK (role IN ('customer','admin'))
);
CREATE TABLE IF NOT EXISTS restaurants (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  description TEXT,
  address TEXT NOT NULL,
  phone TEXT,
  open_hours TEXT,
  category TEXT NOT NULL,
  image_url TEXT,
  capacity INTEGER NOT NULL DEFAULT 20 CHECK (capacity > 0)
);
CREATE TABLE IF NOT EXISTS reservations (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id),
  restaurant_id INTEGER NOT NULL REFERENCES restaurants(id),
  date TEXT NOT NULL,
  time TEXT NOT NULL,
  party_size INTEGER NOT NULL CHECK (party_size > 0),
  contact_name TEXT NOT NULL,
  contact_phone TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT '待確認' CHECK (status IN ('待確認','已確認','已取消','已完成')),
  created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE TABLE IF NOT EXISTS queue (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id),
  restaurant_id INTEGER NOT NULL REFERENCES restaurants(id),
  party_size INTEGER NOT NULL CHECK (party_size > 0),
  joined_at TEXT NOT NULL DEFAULT (datetime('now','localtime')),
  position INTEGER NOT NULL,
  status TEXT NOT NULL DEFAULT '候位中' CHECK (status IN ('候位中','已通知','已入座','已取消'))
);
CREATE INDEX IF NOT EXISTS idx_res_slot ON reservations(restaurant_id, date, time);
CREATE INDEX IF NOT EXISTS idx_res_user ON reservations(user_id);
CREATE INDEX IF NOT EXISTS idx_queue_rest ON queue(restaurant_id, position);
CREATE TABLE IF NOT EXISTS login_failures (id INTEGER PRIMARY KEY AUTOINCREMENT, key TEXT NOT NULL, ts REAL NOT NULL);
CREATE INDEX IF NOT EXISTS idx_fail_key ON login_failures(key, ts);
