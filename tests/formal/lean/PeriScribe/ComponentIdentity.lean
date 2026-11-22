import Std

namespace PeriScribe.ComponentIdentity

/-- Tokens identify immutable source-row occurrences, ordered canonically. -/
def anchor : List Nat → Option Nat := List.min?

theorem anchor_none_iff (rows : List Nat) : anchor rows = none ↔ rows = [] :=
  List.min?_eq_none_iff

theorem anchor_member (rows : List Nat) (value : Nat)
    (selected : anchor rows = some value) : value ∈ rows :=
  List.min?_mem selected

theorem anchor_le_member (rows : List Nat) (value member : Nat)
    (selected : anchor rows = some value) (present : member ∈ rows) :
    value ≤ member :=
  (List.min?_eq_some_iff.mp selected).2 member present

theorem anchor_unique (rows : List Nat) (value : Nat) (present : value ∈ rows)
    (least : ∀ member ∈ rows, value ≤ member) : anchor rows = some value :=
  List.min?_eq_some_iff.mpr ⟨present, least⟩

theorem anchor_permutation (first second : List Nat) (same : first.Perm second) :
    anchor first = anchor second := by
  apply Option.ext
  intro value
  simp only [anchor, List.min?_eq_some_iff, same.mem_iff]

theorem separate_components_distinct (first second : List Nat) (a b : Nat)
    (apart : ∀ value ∈ first, value ∉ second)
    (one : anchor first = some a) (two : anchor second = some b) : a ≠ b := by
  intro same
  exact apart a (anchor_member first a one) (same ▸ anchor_member second b two)

theorem retained_anchor_stable (old added : List Nat) (value : Nat)
    (selected : anchor old = some value)
    (later : ∀ member ∈ added, value ≤ member) :
    anchor (old ++ added) = some value := by
  apply anchor_unique
  · exact List.mem_append_left _ (anchor_member old value selected)
  · intro member present
    rcases List.mem_append.mp present with previous | fresh
    · exact anchor_le_member old value member selected previous
    · exact later member fresh

theorem merged_anchor (left right : List Nat) (a b : Nat)
    (one : anchor left = some a) (two : anchor right = some b) :
    anchor (left ++ right) = some (min a b) := by
  unfold anchor at *
  simpa only [List.minOn?_id, one, two, Option.merge, minOn_id] using
    List.minOn?_append left right id

theorem split_retaining_anchor (whole part : List Nat) (value : Nat)
    (selected : anchor whole = some value) (subset : ∀ row ∈ part, row ∈ whole)
    (retained : value ∈ part) : anchor part = some value := by
  exact anchor_unique part value retained (fun row present =>
    anchor_le_member whole value row selected (subset row present))

inductive Key where
  | identifier (value : Nat)
  | component (value : Nat)
  | name (value : Nat)
  deriving DecidableEq, BEq, Repr

def key (identifier component : Option Nat) (name : Nat) : Key :=
  match identifier, component with
  | some value, _ => .identifier value
  | none, some value => .component value
  | none, none => .name name

def aliases (identifier component : Option Nat) (name : Nat) : List Key :=
  (identifier.toList.map Key.identifier) ++ (component.toList.map Key.component) ++
    if identifier.isNone && component.isNone then [.name name] else []

theorem namesakes_separate (a b name : Nat) (different : a ≠ b) :
    key none (some a) name ≠ key none (some b) name := by
  simpa [key] using different

theorem component_not_external (a b : Nat) :
    key none (some a) b ≠ key (some a) none b := by simp [key]

theorem component_alias_retained_on_enrichment (identifier component name : Nat) :
    Key.component component ∈ aliases (some identifier) (some component) name := by
  simp [aliases]

theorem anonymous_component_not_name_claim (component name : Nat) :
    Key.name name ∉ aliases none (some component) name := by simp [aliases]

def componentAliases (rows : List Nat) : List Key := rows.map Key.component

theorem former_anchor_remains_claimable (former current : List Nat) (value : Nat)
    (selected : anchor former = some value)
    (retained : ∀ row ∈ former, row ∈ current) :
    Key.component value ∈ componentAliases current := by
  simp only [componentAliases, List.mem_map]
  exact ⟨value, retained value (anchor_member former value selected), rfl⟩

theorem merged_aliases_preserve_both_histories (left right : List Nat)
    (a b : Nat) (one : anchor left = some a) (two : anchor right = some b) :
    Key.component a ∈ componentAliases (left ++ right) ∧
      Key.component b ∈ componentAliases (left ++ right) := by
  exact ⟨former_anchor_remains_claimable left _ a one
      (fun _ member => List.mem_append_left _ member),
    former_anchor_remains_claimable right _ b two
      (fun _ member => List.mem_append_right _ member)⟩

theorem component_alias_exact (rows : List Nat) (value : Nat) :
    Key.component value ∈ componentAliases rows ↔ value ∈ rows := by
  simp [componentAliases]

structure Row where
  occurrence : Nat
  owner : Key
  datum : Nat
  deriving DecidableEq, Repr

def history (owner : Key) (rows : List Row) : List Row :=
  rows.filter (fun row => decide (row.owner = owner))

theorem history_exact (owner : Key) (rows : List Row) (row : Row) :
    row ∈ history owner rows ↔ row ∈ rows ∧ row.owner = owner := by simp [history]

theorem selected_once (first second : Key) (rows : List Row) (row : Row)
    (one : row ∈ history first rows) (two : row ∈ history second rows) :
    first = second := by
  have a := (history_exact first rows row).mp one
  have b := (history_exact second rows row).mp two
  exact a.2.symm.trans b.2

theorem no_namesake_leak (a b name : Nat) (rows : List Row) (row : Row)
    (apart : a ≠ b) (one : row ∈ history (key none (some a) name) rows) :
    row ∉ history (key none (some b) name) rows := by
  intro two
  exact namesakes_separate a b name apart (selected_once _ _ rows row one two)

theorem history_order_preserved (owner : Key) (rows : List Row) :
    (history owner rows).Sublist rows := List.filter_sublist

/-- Reserved prefix tokens stand for name:, component:, and id: respectively. -/
inductive StorageKey where
  | identifier (value : List Nat)
  | component (value : List Nat)
  | name (value : List Nat)
  deriving DecidableEq, Repr

def encode : StorageKey → List Nat
  | .name value => 0 :: value
  | .component value => 1 :: value
  | .identifier [] => []
  | .identifier (head :: rest) =>
    if head ≤ 2 then 2 :: head :: rest else head :: rest

def decode : List Nat → StorageKey
  | 0 :: rest => .name rest
  | 1 :: rest => .component rest
  | 2 :: rest => .identifier rest
  | other => .identifier other

theorem decode_encode (value : StorageKey) : decode (encode value) = value := by
  cases value with
  | name text => rfl
  | component text => rfl
  | identifier text =>
    cases text with
    | nil => rfl
    | cons head rest =>
      by_cases reserved : head ≤ 2
      · simp [encode, reserved, decode]
      · cases head with
        | zero => omega
        | succ head =>
          cases head with
          | zero => omega
          | succ head =>
            cases head with
            | zero => omega
            | succ head => simp [encode, reserved, decode]

theorem storage_encoding_injective (first second : StorageKey)
    (same : encode first = encode second) : first = second := by
  have decoded := congrArg decode same
  simpa only [decode_encode] using decoded

theorem storage_component_external_disjoint (component identifier : List Nat) :
    encode (.component component) ≠ encode (.identifier identifier) := by
  intro same
  have impossible := storage_encoding_injective _ _ same
  cases impossible

theorem storage_name_external_disjoint (name identifier : List Nat) :
    encode (.name name) ≠ encode (.identifier identifier) := by
  intro same
  have impossible := storage_encoding_injective _ _ same
  cases impossible

end PeriScribe.ComponentIdentity
