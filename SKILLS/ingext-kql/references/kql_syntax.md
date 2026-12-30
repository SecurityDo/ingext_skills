# KQL syntax cheat sheet

KQL (Kusto Query Language) reads top-to-bottom, piped through `|`.

## Shape of a query

```
<TableName>
| where <condition>
| extend <newCol> = <expr>
| summarize <agg>... by <col>...
| project <col>, <col>, ...
| order by <col> [asc|desc]
| top <N> by <col> [asc|desc]
```

Start with a table name. Each `|` takes the previous stage's rows as input.

## Filtering — `where`

```
| where status == 200
| where UserPrincipalName contains "@contoso.com"
| where srcip in ("10.0.0.1", "10.0.0.2")
| where TimeGenerated > ago(6h)
| where TimeGenerated between (datetime("2026-01-01") .. datetime("2026-01-02"))
```

`TimeGenerated` is the time column of the Azure and FortiGate tables. Most other stream tables use `timestamp`: see "Default time range" in `SKILL.md`.

### Comparing strings

| Operator | Upper and lower case | Matches |
|---|---|---|
| `==`, `!=`, `in (...)`, `!in (...)` | must match | the whole value |
| `matches regex "..."` | must match | a regular expression |
| `=~`, `!~`, `in~ (...)` | ignored | the whole value |
| `contains` | ignored | the text anywhere, **also inside a longer word** |
| `has` (`has_any ("a", "b")` for several) | ignored | whole words |
| `startswith`, `endswith` | ignored | the start or the end of the value |

- **Don't use the `_cs` operators.** The engine doesn't support them: `contains_cs`, `has_cs` and `startswith_cs` fail to parse ("mismatched input"). When case matters, use `==` on the whole value or `matches regex` on a part of it.
- **`contains` also finds the opposite.** `"Incorrect password" contains "correct password"` is true, because "Incorrect" ends in "correct". `has` returns false there, since it compares whole words. The same goes for "active" in "inactive" and "success" in "unsuccessful".
- **Read an outcome with `==` on the field itself, never with `contains` on the JSON around it.** `AuthenticationDetails contains "Correct password"` counts wrong passwords as right ones. Unpack the field first:

  ```
  AzureSigninLogs
  | where TimeGenerated > ago(1d)
  | mv-expand step = parse_json(tostring(AuthenticationDetails))
  | where tostring(step.authenticationStepResultDetail) == "Correct password"
  ```

  `mv-expand` gives one row per authentication step, so `count()` counts steps, not sign-ins.

## Aggregating — `summarize`

```
| summarize count() by srcip
| summarize total=sum(bytes), requests=count() by srcip
| summarize count() by bin(TimeGenerated, 5m)
```

Common aggregators: `count()`, `sum(col)`, `avg(col)`, `min(col)`, `max(col)`, `dcount(col)`, `count_distinct(col)`, `make_set(col)`, `make_list(col)`, `percentile(col, 95)`.

`dcount(col)` is an estimate, off by up to about 1%. `count_distinct(col)` is exact.

**Without a `by`, both can be one too high.** This is an engine bug, seen when the filter matches few rows. When it matches none, both return **1** while `count()` returns 0. So always put `count()` beside them, and never read a 1 as a hit on its own. For a safe number, count with a `by`, or group twice:

```
| summarize n = count() by key = tostring(Id)
| summarize distinct_keys = count()
```

Grouping twice also works for large counts: the first step kept all of about 160,000 groups in a test.

`bin(col, <duration>)` buckets values — use for time-series charts.

## Several summaries in one pass — `fork`

```
| where TimeGenerated > ago(1d)
| fork
    BySrc  = (summarize hits = count() by srcip | top 10 by hits desc)
    ByDst  = (summarize hits = count() by dstip | top 10 by hits desc)
    Denied = (where action == "deny" | count)
```

One read of the table feeds every subquery; the result has one table per subquery (`BySrc`, `ByDst`, `Denied`). Name with `Name = (...)` or a trailing `| as Name`; unnamed ones are `Fork_1`, `Fork_2`, ... `fork` is the last operator. See `examples/fork.md`.

## Projecting / extending

```
| project srcip, dstip, TimeGenerated
| extend hour = bin(TimeGenerated, 1h)
| project-rename src = srcip, dst = dstip
```

## Sorting & limiting

```
| top 10 by count_ desc
| order by TimeGenerated desc
| take 100
```

`top N by col` is equivalent to `order by col | take N` but more efficient.

`order by` sorts the merged result of every shard, with or without a `summarize` before it. It cannot re-sort if a later `project`/`extend` drops or reassigns the sort key, so sort last.

## Time helpers

- `ago(<duration>)` → a point in time N ago. Durations: `1s`, `5m`, `2h`, `1d`, `7d`.
- `now()` → current time.
- `datetime("2026-01-01T00:00:00Z")` → explicit point. Keep the quotes.
- `between(a .. b)` → inclusive range.
- `bin(TimeGenerated, 5m)` → floor to 5-minute bucket.

## String / type helpers

- `tolower(s)`, `toupper(s)`, `strlen(s)`, `substring(s, start, len)`.
- `split(s, "/")` → array.
- `parse_json(s)` → dynamic.
- `toint(s)`, `tolong(s)`, `todouble(s)`, `tostring(x)`.
- Not supported: `extract_all`, `pack_all`. Use `extract` or `split`, and name the columns you need.
