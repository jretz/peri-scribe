import PeriScribe.IdentityTransfer
import PeriScribe.OracleProtocol

open PeriScribe.OracleProtocol

namespace PeriScribe.IdentityTransferOracle

def natural : String → Except String Nat := readNatural "Invalid natural"

def integer : String → Except String Int := readInteger "Invalid integer"

def optional : String → Except String (Option Nat) := readOptional "n" natural

def words (text : String) : List String :=
  if text = "n" then [] else text.trimAscii.toString.splitOn " " |>.filter (· != "")

def numbers (text : String) : Except String (List Nat) := (words text).mapM natural

def colonNumbers (text : String) : Except String (List Nat) :=
  if text = "n" ∨ text = "" then pure [] else (text.splitOn ":").mapM natural

def pair (text : String) : Except String (Nat × Nat) := do
  match text.splitOn "," with
  | [first, second] => return (← natural first, ← natural second)
  | _ => throw "Expected natural,natural pair"

def pairs (text : String) : Except String (List (Nat × Nat)) := (words text).mapM pair

def owners (values : List (Nat × Nat)) : IdentityTransfer.Owners := (values.lookup ·)

def lineageEntry (text : String) : Except String (Nat × List Nat) := do
  match text.splitOn "," with
  | [alias, histories] => return (← natural alias, ← colonNumbers histories)
  | _ => throw "Expected alias,history-list"

def lineage (text : String) : Except String IdentityTransfer.Lineage := do
  let entries ← (words text).mapM lineageEntry
  return fun alias => entries.filter (fun entry => entry.1 == alias) |>.flatMap Prod.snd

def fire (text : String) : Except String IdentityTransfer.Fire := do
  match text.splitOn "," with
  | [identity, time, aliases, additional] =>
    return ⟨← natural identity,
      ← if time = "n" then pure none else some <$> integer time,
      ← colonNumbers aliases, ← colonNumbers additional⟩
  | _ => throw "Expected identity,time,aliases,additional-histories"

def fires (text : String) : Except String (List IdentityTransfer.Fire) :=
  (words text).mapM fire

def selected (value : Option Nat) : Int := (value.map Int.ofNat).getD (-1)

def encodedSets (queries : List Nat) (result : IdentityTransfer.Lineage) : String :=
  renderFields (queries.flatMap fun query =>
    let values := (result query).eraseDups.mergeSort
    Int.ofNat values.length :: values.map Int.ofNat)

/- A claimant's reachable histories depend on the shared lineage and its own record.
   The whole-publication and singleton queries use the same immutable inventory. -/
def contendersFrom (inventory : List (IdentityTransfer.Fire × List Nat))
    (history : Nat) : List IdentityTransfer.Fire :=
  (inventory.filter fun row => row.2.contains history).map Prod.fst

theorem contenders_from_exact (known : IdentityTransfer.Lineage)
    (current : List IdentityTransfer.Fire) (history : Nat) :
    contendersFrom (current.map (fun item => (item, IdentityTransfer.reachable known item)))
      history = IdentityTransfer.contenders known current history := by
  induction current with
  | nil => rfl
  | cons item rest ih =>
    by_cases member : history ∈ IdentityTransfer.reachable known item <;>
      simp [contendersFrom, IdentityTransfer.contenders, member] at ih ⊢ <;>
      rw [ih]

def claimInventory (known : IdentityTransfer.Lineage) (current : List IdentityTransfer.Fire)
    (queries : List Nat) : List Int :=
  let inventory := current.map (fun item => (item, IdentityTransfer.reachable known item))
  let whole := queries.map (fun history => selected
    ((IdentityTransfer.latest (contendersFrom inventory history)).map IdentityTransfer.Fire.identity))
  let singleton := inventory.flatMap (fun row => queries.map (fun history =>
    if row.2.contains history then Int.ofNat row.1.identity else -1))
  whole ++ singleton

theorem claim_inventory_exact (known : IdentityTransfer.Lineage)
    (current : List IdentityTransfer.Fire) (queries : List Nat) :
    claimInventory known current queries =
      ([current] ++ current.map (fun fire => [fire])).flatMap (fun scope =>
        queries.map (fun history => selected (IdentityTransfer.claimant known scope history))) := by
  simp only [claimInventory, contenders_from_exact, List.singleton_append, List.flatMap_cons,
    List.flatMap_map, IdentityTransfer.claimant]
  congr 1
  apply congrArg List.flatten
  apply List.map_congr_left
  intro fire present
  apply List.map_congr_left
  intro history selectedHistory
  by_cases reachable : history ∈ IdentityTransfer.reachable known fire <;>
    simp [IdentityTransfer.contenders, IdentityTransfer.latest, selected, reachable]

def respond (line : String) : Except String String := do
  match line.splitOn "|" with
  | ["claim-inventory", queries, rawLineage, rawFires] =>
    let known ← lineage rawLineage
    let current ← fires rawFires
    return renderFields (claimInventory known current (← numbers queries))
  | ["claim", queries, rawLineage, rawFires] =>
    let known ← lineage rawLineage
    let current ← fires rawFires
    return renderFields ((← numbers queries).map (fun history =>
      selected (IdentityTransfer.claimant known current history)))
  | ["transfer", queries, previous, rawLineage, rawFires, rawWriters] =>
    let old := owners (← pairs previous)
    let known ← lineage rawLineage
    let current ← fires rawFires
    let writers := owners (← pairs rawWriters)
    if current.any (fun value => (writers value.identity).isNone) then
      throw "Every current claimant requires a writer mapping"
    let result := IdentityTransfer.transfer old known current
      (fun identity => (writers identity).getD identity)
    return renderFields
      ((← numbers queries).map (fun history => selected (result history)))
  | ["inherit", writer, rawOwners, records] =>
    let inherited := IdentityTransfer.inheritedRecords (owners (← pairs rawOwners))
      (← pairs records) (← natural writer)
    return renderFields (inherited.mergeSort.map Int.ofNat)
  | ["novel", writer, rawOwners, records, current] =>
    let result := IdentityTransfer.novel (owners (← pairs rawOwners))
      (← pairs records) (← natural writer) (← numbers current)
    return if result then "1" else "0"
  | ["lineage", queries, previous, aliases, histories] =>
    let result := IdentityTransfer.extendLineage (← lineage previous)
      (← numbers aliases) (← numbers histories)
    return encodedSets (← numbers queries) result
  | ["learn", queries, histories, previous, aliases, original, rawOwners, writer] =>
    let result := IdentityTransfer.learn (← lineage previous) (← numbers aliases)
      (← numbers original) (← numbers histories) (owners (← pairs rawOwners))
      (← natural writer)
    return encodedSets (← numbers queries) result
  | ["project", rawOwners, records] =>
    let result := IdentityTransfer.project (owners (← pairs rawOwners))
      (← pairs records)
    return renderFields (result.flatMap (fun value =>
      [Int.ofNat value.1, Int.ofNat value.2]))
  | ["ack", previous, current] =>
    let records := IdentityTransfer.acknowledgedRecords (← pairs previous)
      (← pairs current)
    let result := records.mergeSort (fun a b => a.1 < b.1 || (a.1 == b.1 && a.2 ≤ b.2))
    return renderFields (result.flatMap (fun value =>
      [Int.ofNat value.1, Int.ofNat value.2]))
  | ["chooseWriter", preferred, won] =>
    return toString (selected (IdentityTransfer.chooseWriter (← numbers won)
      (← optional preferred)))
  | _ => throw "Invalid identity-transfer operation"

end PeriScribe.IdentityTransferOracle

def main : IO UInt32 :=
  runOracle PeriScribe.IdentityTransferOracle.respond
