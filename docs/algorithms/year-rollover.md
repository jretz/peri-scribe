# Year rollover

A live run pins its year to the clock in `America/Los_Angeles` at startup. A
December run ending after midnight still owns December. Its workers and uploads
use that same directory. The shared monthly logs use the time of each entry.

## Complexity assessment

| Dimension | Score | Reason |
| --- | --- | --- |
| History and state | 3 | An unfinished collection, journal, rebuild and upload have different completion points. |
| Rule interaction | 3 | A previous identity, discovery correction and December activity affect January membership. |
| Mathematical reasoning | 2 | Strict percentages, absolute thresholds and half-open time windows interact. |
| Scale and representation | 2 | Whole-feed comparisons and grouped history need different row sets. |
| Failure and concurrency | 3 | Successive years can contend for a lease during publication and restart independently. |

The total is 13, in the complex tier. See [season.py](../../src/peri_scribe/season.py)
and [rollover.py](../../src/peri_scribe/sources/rollover.py).

## Which history belongs to January?

Use resolved fire groups across the US. A new discovery in this year qualifies.
Without a discovery time, use known prior identifiers and the earliest observation.
An unfamiliar undated fire can enter the dataset. A first appearance without any
reliable date or prior identity cannot establish the true year. The latest dated
nonempty discovery evidence takes precedence over an earlier report.

For earlier fires, test reported acres and mapped acres independently. A 100-acre
report and a 130-acre map by themselves provide no comparable growth measurement.
Evaluate the [activity windows](fire-activity.md) immediately before midnight. An
older fire needs evidence of recent growth with a measured baseline. A fire first
discovered or observed within the final seven days can qualify with its first
mapping. In either case the stream needs a positive acreage **B** from the final
seven days of December. Use its latest measurement in that interval.

![January growth compared with a December baseline](assets/year-growth.svg)

The same 15-acre increase from 2,000 acres qualifies on January 2 and fails on
January 4. The first three days end at midnight starting January 4 Pacific time.
Use the feed area in acres when available and measure the polygon otherwise.
Test each January observation **A** against **B**. The increase **A − B** must
exceed 10 acres and satisfy at least one row in this table.

| Time after midnight | Additional test |
| --- | --- |
| Less than three days | More than 0.5% of B |
| Less than seven days | More than 25 acres or more than 1% of B |

The lower boundary includes midnight. Equality with a growth threshold fails
that test. A later shrinkage leaves the qualifying observation in history. A
delayed administrative change with no comparable expansion fails. A correction
large enough to look like growth can still qualify. The policy describes
observations, and cannot prove a physical cause.

## Inputs and recovery

| Durable evidence | Next live action |
| --- | --- |
| No current or preceding dataset | Start a fresh collection. Feeds without local comparison data download in full. |
| Previous dataset and no completed seed | Lock the previous year first. Seed comparisons and require all derived stages. |
| `season.json` with inherited data and no successful collection | Retry incrementally. Preserve snapshots from feeds that already succeeded. |
| Successful collection time | Resume ordinary scheduling, including any outstanding derived work. |

A directory alone is insufficient evidence of success. The lock creates it even
when nothing has been collected. A seed publishes its checkpoint after its inputs.
Collection advances the timestamp on success even when no derived work runs.
An offline selection requires that timestamp. Both workers receive it for
activity calculations and leave live pending work and publication state alone.

- A `baseline.gpkg` in each feed directory supplies the latest feature per object
  ID. Reconstructing the feed cache starts with this baseline. Its name excludes
  it from raw snapshot discovery, so unchanged features cannot replay as new fires.
- `previous_ids.json` preserves earlier identities even for dormant fires.
  `sources/000-history/` stages the complete evidence for plausible candidates,
  including observations from an invocation that spanned midnight. Only qualifying
  groups join the annual index and history. Scoring, ranking and progression then
  see the same history. The annual generation includes the identifier digest.
- Each stable reference file can be hard-linked. Remove or replace a file between
  runs to refresh it. In-place edits would affect both names. Mutable data uses
  private copies. Removing an older directory leaves the new dataset usable.

The earlier lease precedes the live lease. Contention releases any acquired lease
and skips the invocation. Under the earlier lease, recover pending updates and
finish deferred or incomplete stages from saved inputs. `finalized` records local
completion. If a previous upload fails, the next publishing run retries only that
KMZ. `closed` follows upload success. A failed closeout is logged and leaves the
new collection able to proceed. A live publish copies the annual KMZ, viewer HTML
and viewer JSON individually while the lease still excludes another writer.
Each remote object can succeed independently. A retry sends all three again.

Seeding reads the previous sources once for grouping and rereads candidate files
for copying. Its peak memory includes the previous grouped records. For N rows
and K identifiers, annual selection adds O(N + K) storage and linear scanning
plus the existing activity sorts, at worst O(N log N). The projection cache
avoids decoding unchanged geometry. Rebuilding an archive needs no older directory.

## Verification

[YearRollover](../../tests/formal/tla/YearRollover.tla) bounds the lifecycle to
two feeds and one earlier archive, and checks interruption points for combining
two identical log segments. [FireActivity](../../tests/formal/lean/PeriScribe/FireActivity.lean)
defines exact strict growth comparisons. [Conformance tests](../../tests/formal/conformance/test_year_rollover.py)
compare the implementation with these references. [Lifecycle tests](../../tests/tests/standard/peri_scribe/test_season.py)
exercise real leases and retries. [Source tests](../../tests/tests/standard/peri_scribe/sources/test_rollover.py)
remove the earlier directory before testing the decision. See also
[log recovery](log-retention.md). The checks assume cooperating writers,
atomic local file replacement and remote success reported accurately by rclone.
