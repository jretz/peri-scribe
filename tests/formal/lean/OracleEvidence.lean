import PeriScribe.PerimeterVersions
import PeriScribe.PublicationCandidates
import PeriScribe.OracleProtocol

open PeriScribe.OracleProtocol

namespace PeriScribe.EvidenceOracle

/-- Invalid vectors fail rather than silently changing the conformance domain. -/
def natural : String → Except String Nat := readNatural "Expected natural number"

def optional : String → Except String (Option Nat) := readOptional "-1" natural

def boolean (value : String) : Except String Bool :=
  if value = "0" then pure false
  else if value = "1" then pure true else throw "Expected Boolean"

def members (mask : Nat) : List Nat :=
  (List.range 32).filter (fun value => mask / 2 ^ value % 2 == 1)

def mask (values : List Nat) : Nat :=
  values.eraseDups.foldl (fun result value => result + 2 ^ value) 0

def observation (value : String) : Except String PerimeterVersions.Observation := do
  match value.splitOn "," with
  | [identity, time, published, serial, object, feed, source, category, start, width,
      capture, sameYear, flight, ancestors] =>
    return ⟨← natural identity, ← natural time, ← natural published, ← natural serial,
      ← natural object, ← natural feed, ← natural source, ← natural category,
      ← natural start, ← natural width, ← optional capture, ← boolean sameYear,
      ← boolean flight, members (← natural ancestors)⟩
  | _ => throw "Expected observation vector"

def observationsText (values : List PerimeterVersions.Observation) : String :=
  renderFields (values.flatMap fun value =>
    [value.identity, value.time, mask (PerimeterVersions.lineage value)])

def mapping (value : String) : Except String PublicationCandidates.Mapping := do
  match value.splitOn "," with
  | [identity, identifiers, order, captured, shape, area, collapsed] =>
    return ⟨← natural identity, members (← natural identifiers), ← natural order,
      ← natural captured, ← natural shape, ← optional area, ← boolean collapsed⟩
  | _ => throw "Expected mapping vector"

def pair (value : String) : Except String (Nat × Nat) := do
  match value.splitOn "," with
  | [first, second] => return (← natural first, ← natural second)
  | _ => throw "Expected pair"

def survey (value : String) : Except String PerimeterVersions.Survey := do
  match value.splitOn "," with
  | [time, area, shape, capture, sameYear, flight] =>
    return ⟨← natural time, ← natural area, ← natural shape, ← optional capture,
      ← boolean sameYear, ← boolean flight⟩
  | _ => throw "Expected survey vector"

def surveyFlags (values : List PerimeterVersions.Survey)
    (difference : Nat → Nat → Nat) : List Nat :=
  (values.foldl (fun (state : Option PerimeterVersions.Survey × List Nat) current =>
    let fresh := PerimeterVersions.surveyed state.1 current difference
    (PerimeterVersions.surveyStep state.1 current difference,
      state.2 ++ [if fresh then 1 else 0])) (none, [])).2

def comparison (value : String) : Except String PublicationCandidates.Comparison := do
  match value.splitOn ":" with
  | [current, "none"] => return ⟨← mapping current, none⟩
  | [current, baseline] => return ⟨← mapping current, some (← mapping baseline)⟩
  | _ => throw "Expected current:baseline"

def rawSource (value : String) : Except String PublicationCandidates.RawSource := do
  match value.splitOn ":" with
  | [file, object, item] => return ⟨← natural file, ← natural object, ← mapping item⟩
  | _ => throw "Expected file:object:mapping"

def respond (words : List String) : Except String String := do
  match words with
  | ["capture", previous, current] =>
    return if PerimeterVersions.newCapture (← observation previous)
      (← observation current) then "1" else "0"
  | "identical" :: current :: values =>
    let result := PerimeterVersions.timeFirstIndex (← values.mapM observation)
      (← observation current)
    return (result.map toString).getD "-1"
  | "collapse" :: values =>
    return observationsText (PerimeterVersions.collapse (← values.mapM observation))
  | "revisions" :: values =>
    return observationsText ((PerimeterVersions.revisionGroups
      (← values.mapM observation)).map PerimeterVersions.RevisionGroup.retained)
  | "absorb" :: current :: preferred =>
    let item ← observation current
    let choices ← preferred.mapM observation
    return match PerimeterVersions.absorb item choices with
    | none => "-1"
    | some result => observationsText result
  | "survey" :: differences :: values =>
    let matrix ← (differences.splitOn ",").mapM natural
    let count := matrix.length.sqrt
    if count * count != matrix.length then throw "Expected square difference matrix"
    return renderFields (surveyFlags (← values.mapM survey)
      (fun first second => (matrix[first * count + second]?).getD 0))
  | "first" :: values =>
    return renderFields (PublicationCandidates.firstCaptures (← values.mapM mapping))
  | "candidates" :: aliases :: values =>
    let pairs ← if aliases == "none" then pure [] else
      (aliases.splitOn ";").mapM pair
    let result := PublicationCandidates.candidateFold (some ⟨pairs, []⟩)
      (← values.mapM mapping)
    return match result with
    | none => "-1"
    | some state =>
      renderFields (state.mappings.flatMap fun (key, item) => [key, item.identity])
  | "compare" :: threshold :: values =>
    let limit ← natural threshold
    let result := PublicationCandidates.comparisons (← values.mapM comparison)
    return match result with
    | none => "1 1 0 -1"
    | some signal => String.intercalate " "
        [if PublicationCandidates.reaches signal limit then "1" else "0", "0",
          toString signal.amount, (signal.identity.map toString).getD "-1"]
  | "raw" :: file :: object :: included :: values =>
    let result := PublicationCandidates.publishedBaseline (← values.mapM rawSource)
      (← natural file) (← natural object) (← boolean included)
    return match result with
    | none => "-1"
    | some none => "-2"
    | some (some item) => toString item.identity
  | _ => throw s!"Unknown evidence request: {words}"

end PeriScribe.EvidenceOracle

def main : IO UInt32 :=
  runOracle fun line => PeriScribe.EvidenceOracle.respond (spaceFields line)
