create table if not exists person (
    id integer primary key,
    name text not null unique collate nocase,
    role text not null check (role in ('buyer', 'owner')),
    password text not null
);
create table if not exists session (
    key text primary key,                       -- only a hash of the cookie is kept
    person integer not null references person,
    until integer not null
);
create table if not exists attempt (name text not null collate nocase, address text not null, at integer not null);

create table if not exists file (
    id integer primary key,
    kind text not null check (kind in ('history', 'sales', 'stock')),
    name text not null,
    sha256 text not null,
    person integer references person,
    brought_at text not null,
    row_count integer not null
);
create table if not exists sale (
    file integer not null references file,
    sheet text not null, line integer not null,
    invoice text not null, code text not null, product text not null, name text not null,
    units integer not null, at integer not null, price real not null,
    customer text not null, country text not null,
    use text not null
);
create index if not exists sale_at on sale (at);
create index if not exists sale_product on sale (product, at);

create table if not exists shut (               -- weeks in which the shop does not sell
    week text primary key, person integer references person, at text not null
);
create table if not exists setting (            -- the assumptions of the owner. The last one that is ready counts
    id integer primary key,
    person integer references person, at text not null, ready_at text,
    state text not null check (state in ('working', 'ready', 'failed')),
    margin real not null, storage real not null, delivery integer not null, lost real not null, smallest real not null,
    reserves text not null,                     -- for new, slow, medium and fast products
    result text                                 -- what each rule would have cost, worked out with these assumptions
);

create table if not exists monday (
    day text primary key,
    state text not null check (state in ('working', 'ready', 'failed')),
    sales_file integer not null references file,
    stock_file integer not null references file,
    until text, made_at text, rule text, reserve text,
    margin real, storage real, delivery integer, lost real, smallest real,
    shut text not null default '',              -- shut weeks through which this order has to last
    unwanted text not null default '',          -- gaps that count as not wanted in this list
    trouble text                                -- why the list could not be made again. The one before it stays
);
create table if not exists stock (
    day text not null references monday, product text not null,
    in_stock integer not null check (in_stock >= 0), on_the_way integer not null check (on_the_way >= 0),
    primary key (day, product)
);
create table if not exists line (
    day text not null references monday, product text not null, name text not null,
    buy real not null,                          -- assumed purchase price, in pounds and pence
    sells integer not null, counted integer not null,
    in_stock integer not null, on_the_way integer not null,
    grp text not null, need integer not null,
    low integer, high integer,                  -- empty while there is too little past for a range
    reserve integer not null, goal integer not null,
    suggested integer not null, quantity integer not null check (quantity >= 0), why text not null,
    gap text,                                   -- first week in which the shelf may have been empty
    extra integer not null default 0 check (extra >= 0),        -- added by the buyer for very large orders
    primary key (day, product)
);
create table if not exists change (
    day text not null, product text not null, person integer not null references person,
    at text not null, was integer not null, became integer not null
);
create table if not exists model (key text primary key, words text not null, made_at text not null);
create table if not exists large_order (
    day text not null references monday, invoice text not null, product text not null, name text not null,
    units integer not null, usual integer not null, customer text not null,
    before integer not null, again integer not null, last text,         -- earlier very large orders of this customer
    extra integer, person integer references person, at text,           -- empty until the buyer has decided. 0 is left out
    primary key (day, invoice, product)
);
create table if not exists shelf (              -- what the buyer said about weeks without a sale
    product text not null, week text not null, empty integer not null,
    day text not null,                          -- the Monday from which the answer counts
    person integer not null references person, at text not null,
    primary key (product, week)
);
create table if not exists taken_back (
    day text not null, person integer not null references person, at text not null,
    sales_file integer not null references file, stock_file integer not null references file, changes integer not null
);
