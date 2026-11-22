import PeriScribe.IncrementalCollection
import PeriScribe.PointConstruction
import PeriScribe.OracleProtocol

open PeriScribe.OracleProtocol

namespace PeriScribe.IngestionOracle

def natural : String → Except String Nat := readNatural "Expected natural number"

def integer : String → Except String Int := readInteger "Expected integer"

def boolean (text : String) : Except String Bool :=
  match text with
  | "0" => pure false
  | "1" => pure true
  | _ => throw "Expected Boolean 0 or 1"

def optional : String → Except String (Option Int) := readOptional "null" integer

def row (text : String) : Except String IncrementalCollection.Row := do
  match text.splitOn "," with
  | [id, name, active, modified, geometry] =>
    return ⟨← natural id, ← natural name, ← boolean active, ← optional modified,
      ← natural geometry⟩
  | _ => throw "Expected id,name,active,modified,geometry"

def rows (text : String) : Except String (List IncrementalCollection.Row) :=
  if text = "-" then pure [] else (text.splitOn ";").mapM row

def point (text : String) : Except String SpatialIndex.Point := do
  match text.splitOn "," with
  | [longitude, latitude] => return ⟨← natural longitude, ← natural latitude⟩
  | _ => throw "Expected offset longitude,latitude"

def respond (words : List String) : Except String String := do
  match words with
  | ["select", full, cutoff, stored, current] =>
    return renderFields (IncrementalCollection.select (← rows stored) (← rows current)
      (← integer cutoff) (← boolean full))
  | "recent" :: cutoff :: times =>
    return if IncrementalCollection.recent (← integer cutoff) (← times.mapM optional)
      then "1" else "0"
  | "cutoff" :: overlap :: epoch :: times =>
    return toString (IncrementalCollection.cutoff (← times.mapM optional)
      (← integer overlap) (← integer epoch))
  | ["query", full, same] =>
    return if IncrementalCollection.shouldQuery (← boolean full) (← boolean same)
      then "1" else "0"
  | "partition" :: identifier :: points =>
    let input ← points.mapM point
    return renderFields ((PointConstruction.bucket input (← natural identifier)).flatMap
      fun point => [point.longitude, point.latitude])
  | "build" :: identifier :: points =>
    let input ← points.mapM point
    return renderFields
      ((PointConstruction.buildTile input (← natural identifier)).flatMap
        fun point => [point.longitude, point.latitude])
  | "tiles" :: points =>
    return renderFields (PointConstruction.occupiedTiles (← points.mapM point))
  | _ => throw s!"Unknown ingestion request: {words}"

end PeriScribe.IngestionOracle

def main : IO UInt32 :=
  runOracle fun line => PeriScribe.IngestionOracle.respond (line.splitOn " ")
