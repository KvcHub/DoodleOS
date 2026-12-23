-- The DoodleOS cloud's tables (Cloudflare D1). No email addresses, no names, no IP addresses: an account is a user name,
-- a check value for its password, and locked messages only the family's own computers can read.
create table if not exists accounts(id text primary key, user text unique not null, auth text not null, salt text not null, wrap text not null,
  rauth text not null, rwrap text not null, made integer not null, blocked integer not null default 0);
create table if not exists sessions(token text primary key, account text not null, device text not null, made integer not null, seen integer not null);
create index if not exists sessions_account on sessions(account);
create table if not exists boxes(id text primary key, account text not null, made integer not null);
create table if not exists letters(n integer primary key autoincrement, box text not null, lane text not null, data text not null, at integer not null);
create index if not exists letters_box on letters(box, lane, n);
create table if not exists appfiles(id text primary key, version text not null, url text not null);
create table if not exists rings(account text primary key, data text not null, at integer not null);
create table if not exists apps(id text primary key, account text not null, state text not null default 'pending', version text not null, listing text not null, sha256 text not null, size integer not null,
  made integer not null, changed integer not null, downloads integer not null default 0, stars integer not null default 0, votes integer not null default 0);
create table if not exists uploads(app text not null, version text not null, account text not null, sha256 text not null, size integer not null, listing text not null, state text not null default 'pending', note text, at integer not null, primary key(app, version));
create table if not exists reviews(app text not null, account text not null, user text not null, stars integer not null, body text not null, version text not null, at integer not null, hidden integer not null default 0, primary key(app, account));
create table if not exists themes(id text primary key, account text not null, user text not null, name text not null, accent text not null, wallpaper text, icons text, state text not null default 'pending', at integer not null, likes integer not null default 0, used integer not null default 0);
create table if not exists likes(theme text not null, account text not null, primary key(theme, account));
create table if not exists reports(what text not null, id text not null, account text not null, why text not null, at integer not null, primary key(what, id, account));
create table if not exists rates(k text primary key, n integer not null, until integer not null);
create table if not exists crashes(n integer primary key autoincrement, title text not null, body text not null, version text not null, at integer not null);
create index if not exists crashes_at on crashes(at);
create table if not exists devs(account text primary key, at integer not null);
create table if not exists licenses(app text primary key, license text not null, terms text);
