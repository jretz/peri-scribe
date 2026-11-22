import PeriScribe.Memoization

namespace PeriScribe.GeometryPreparation

/-- A digest selects a shard; the exact payload remains the equality authority. -/
def shard (count digest : Nat) : Nat := digest % count

def partition (count index : Nat) (entries : List (Nat × Nat)) : List (Nat × Nat) :=
  entries.filter (fun entry => shard count entry.1 == index)

theorem shard_membership_is_exact (count index : Nat) (entries : List (Nat × Nat))
    (entry : Nat × Nat) :
    entry ∈ partition count index entries ↔
      entry ∈ entries ∧ shard count entry.1 = index := by
  simp [partition]

theorem every_entry_has_one_shard (count : Nat) (entries : List (Nat × Nat))
    (entry : Nat × Nat) (present : entry ∈ entries) :
    entry ∈ partition count (shard count entry.1) entries := by
  simp [partition, present]

theorem distinct_shards_do_not_share_entries (count first second : Nat)
    (entries : List (Nat × Nat)) (different : first ≠ second)
    (entry : Nat × Nat) (present : entry ∈ partition count first entries) :
    entry ∉ partition count second entries := by
  simp only [shard_membership_is_exact] at present ⊢
  intro other
  exact different (present.2.symm.trans other.2)

/-- Exact byte classes retain their first occurrence position despite hash collisions. -/
def encodingClasses (history : List Nat) : List Nat := history.eraseDups

def encodingPosition (history : List Nat) (payload : Nat) : Nat :=
  (encodingClasses history).idxOf payload

theorem encoding_positions_are_exact (history : List Nat) (first second : Nat)
    (one : first ∈ history) (two : second ∈ history) :
    encodingPosition history first = encodingPosition history second ↔ first = second := by
  have indexed (value : Nat) (member : value ∈ history) :
      (encodingClasses history)[encodingPosition history value]? = some value := by
    have bound := List.idxOf_lt_length_of_mem
      (show value ∈ encodingClasses history by simpa [encodingClasses] using member)
    rw [encodingPosition, List.getElem?_eq_getElem bound, List.getElem_idxOf]
  constructor
  · intro same
    simpa only [same, indexed second two, Option.some.injEq]
      using (indexed first one).symm
  · exact congrArg _

def addEncoding (classes : List Nat) (payload : Nat) : List Nat :=
  if payload ∈ classes then classes else classes ++ [payload]

theorem adding_encoding_preserves_old_positions (classes : List Nat)
    (old fresh : Nat) (present : old ∈ classes) :
    (addEncoding classes fresh).idxOf old = classes.idxOf old := by
  simp only [addEncoding]
  split
  · rfl
  · simp [List.idxOf_append, present]

abbrev ProjectionKey := Nat × Nat
abbrev ProjectionMemo := ProjectionKey → Option Nat

def consistent (transform : ProjectionKey → Nat) (memo : ProjectionMemo) : Prop :=
  Memoization.Valid transform memo

def projected (transform : ProjectionKey → Nat) (memo : ProjectionMemo)
    (key : ProjectionKey) : Nat :=
  Memoization.result transform memo key

def retain (memo : ProjectionMemo) (key : ProjectionKey) (value : Nat) : ProjectionMemo :=
  Memoization.remember memo key value

theorem projection_memo_preserves_transform (transform : ProjectionKey → Nat)
    (memo : ProjectionMemo) (valid : consistent transform memo) (key : ProjectionKey) :
    projected transform memo key = transform key :=
  Memoization.result_equals_derivation transform memo valid key

theorem retaining_projection_preserves_consistency (transform : ProjectionKey → Nat)
    (memo : ProjectionMemo) (valid : consistent transform memo) (key : ProjectionKey) :
    consistent transform (retain memo key (transform key)) := by
  exact Memoization.remember_derived transform memo valid key

theorem projection_keys_keep_source_reference (geometry firstReference secondReference : Nat)
    (different : firstReference ≠ secondReference) :
    (geometry, firstReference) ≠ (geometry, secondReference) := by
  simp [different]

end PeriScribe.GeometryPreparation
