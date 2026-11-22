import Std

namespace PeriScribe

/-- A lookup that requires a unique match rejects empty and ambiguous results. -/
def onlyElement? : List α → Option α
  | [value] => some value
  | _ => none

theorem onlyElement?_eq_some {values : List α} {value : α} :
    onlyElement? values = some value ↔ values = [value] := by
  cases values with
  | nil => simp [onlyElement?]
  | cons first rest => cases rest <;> simp [onlyElement?]

/-- Keeping the first occurrence of each value gives each key a single position. -/
theorem nodup_eraseDups [BEq α] [LawfulBEq α] (values : List α) :
    values.eraseDups.Nodup := by
  cases values with
  | nil => simp
  | cons first rest =>
    rw [List.eraseDups_cons, List.nodup_cons]
    exact ⟨by simp, nodup_eraseDups (rest.filter (fun value => !value == first))⟩
termination_by values.length
decreasing_by
  exact Nat.lt_succ_of_le (List.length_filter_le _ _)

/-- Sorting observations by an ordered key places the keys in nondecreasing order. -/
theorem pairwise_mergeSort_by {α β : Type _} [LE β] [DecidableLE β]
    [Std.IsLinearPreorder β] (key : α → β) (rows : List α) :
    (rows.mergeSort (fun a b => decide (key a ≤ key b))).Pairwise
      (fun a b => key a ≤ key b) := by
  apply List.Pairwise.imp (fun {_ _} ordered => of_decide_eq_true ordered)
  apply List.pairwise_mergeSort
  · simp only [decide_eq_true_eq]
    exact fun _ _ _ => Std.le_trans
  · simp only [Bool.or_eq_true, decide_eq_true_eq]
    exact fun _ _ => Std.le_total

/-- Histories process each timestamp or field key once in ascending order. -/
def sortedDistinct [BEq α] [LE α] [DecidableLE α] (keys : List α) : List α :=
  keys.eraseDups.mergeSort (fun a b => decide (a ≤ b))

theorem sortedDistinct_ordered [BEq α] [LE α] [DecidableLE α] [Std.IsLinearPreorder α]
    (keys : List α) : (sortedDistinct keys).Pairwise (· ≤ ·) :=
  pairwise_mergeSort_by id _

/-- Reversing eligible rows gives the last source row priority when timestamps tie. -/
def latestAtOrBefore (time : α → Int) (cutoff : Int) (rows : List α) : Option α :=
  (rows.filter (fun row => time row ≤ cutoff)).reverse.maxOn? time

/-- A correction at the cutoff wins even when an earlier row has the same timestamp. -/
theorem latestAtOrBefore_last_at_cutoff (time : α → Int) (rows : List α) (last : α) :
    latestAtOrBefore time (time last) (rows ++ [last]) = some last := by
  simp [latestAtOrBefore, List.filter_append, List.reverse_append,
    List.maxOn?_cons_eq_some_maxOn]
  apply List.maxOn_eq_head
  simp

theorem latestAtOrBefore_mem {time : α → Int} {cutoff : Int} {rows : List α}
    (found : latestAtOrBefore time cutoff rows = some selected) :
    selected ∈ rows ∧ time selected ≤ cutoff := by
  simpa using List.maxOn?_mem found

theorem latestAtOrBefore_maximal {time : α → Int} {cutoff : Int} {rows : List α}
    (found : latestAtOrBefore time cutoff rows = some selected) (member : row ∈ rows)
    (eligible : time row ≤ cutoff) : time row ≤ time selected := by
  have present : row ∈ (rows.filter (fun row => time row ≤ cutoff)).reverse := by
    simp [member, eligible]
  have bound := List.le_apply_get_maxOn?_of_mem (f := time) present
  unfold latestAtOrBefore at found
  simpa [found] using bound

end PeriScribe
