import Foundation
import Testing
import ScreenRules

private func link(_ i: Int) -> String { "[link e\(i)] Item \(i)" }
private func folded(_ n: Int) -> [String] { Fold.runs((0..<n).map(link)) }

@Suite struct FoldTests {
    @Test func thirtyInARowStay() { #expect(folded(30).count == 30) }

    @Test func thirtyOneFoldToFirstTenALineAndLastThree() {
        #expect(folded(31).count == 14 && folded(31)[10] == "(18 more like these; mode text reads them all)"
                && folded(31)[0] == link(0) && folded(31).last == link(30))
    }

    @Test func twoHundredKeepTenPlusThreePlusTheLine() { #expect(folded(200).count == 14 && folded(200)[11] == link(197)) }

    private static let posts = (0..<40).flatMap { ["# Post \($0)", "[button e1] Like", "[button e2] Share"] }

    @Test func fortyPostsOfThreeLinesFoldByPost() {
        #expect(Fold.runs(Self.posts).count == 10 * 3 + 1 + 3 * 3 && Fold.runs(Self.posts)[30].hasPrefix("(27 more"))
    }

    @Test func thirtyPostsOfThreeLinesStay() { #expect(Fold.runs(Array(Self.posts.prefix(90))).count == 90) }

    @Test func aDifferentLineInsideBreaksTheRun() { #expect(Fold.runs((0..<40).map { $0 == 20 ? "# Mid" : link($0) }).count == 40) }

    @Test func plainLinesAreNeverFolded() { #expect(Fold.runs(Array(repeating: "page: x", count: 50)).count == 50) }

    @Test func kinds() {
        #expect(Fold.kind("[link e1] a") == "link" && Fold.kind("[field e2 Name]") == "field" && Fold.kind("# H") == "#" && Fold.kind("page: x") == "")
    }

    @Test func regionUnchangedTextFoldsChangedOrEmptyDoesNot() {
        #expect(Fold.regionUnchanged(seen: "a\nb", now: "a\nb") && !Fold.regionUnchanged(seen: "a", now: "b")
                && !Fold.regionUnchanged(seen: nil, now: "a") && !Fold.regionUnchanged(seen: "", now: ""))
    }

    @Test func regionNamesAndTheOneLine() {
        #expect(Fold.regionName("AXLandmarkNavigation") == "navigation" && Fold.regionName("AXLandmarkMain") == nil
                && Fold.regionNote("navigation", items: 40) == "(navigation unchanged, 40 items)")
    }

    @Test func regionLinesReplacedInPlace() { #expect(Fold.replacing(["a", "b", "c", "d"], [(1..<3, "x")]) == ["a", "x", "d"]) }

    @Test func quietWaitsThenSettles() {
        #expect(Fold.quiet(start: 0, lastEvent: 0, now: 0.249) == .waiting && Fold.quiet(start: 0, lastEvent: 0, now: 0.25) == .settled)
    }
    @Test func quietAnEventRestartsTheWindow() {
        #expect(Fold.quiet(start: 0, lastEvent: 1.0, now: 1.2) == .waiting && Fold.quiet(start: 0, lastEvent: 1.0, now: 1.25) == .settled)
    }
    @Test func quietConstantEventsEndAtTwoSecondsCapped() {
        #expect(Fold.quiet(start: 0, lastEvent: 1.9, now: 1.99) == .waiting && Fold.quiet(start: 0, lastEvent: 1.99, now: 2.0) == .capped)
    }
    @Test func quietAnEventBeforeTheStartDoesNotCount() { #expect(Fold.quiet(start: 5, lastEvent: 4.9, now: 5.25) == .settled) }

    @Test func glideMovesForwardAndEndsExactlyOnTheTarget() {
        for (a, b) in [((0.0, 0.0), (3.0, 4.0)), ((100.0, 100.0), (1500.0, 900.0)), ((500.0, 500.0), (0.0, 20.0)), ((7.0, 7.0), (7.0, 7.0))] {
            let path = Fold.glidePath(from: a, to: b)
            let along = path.map { hypot($0.x - a.0, $0.y - a.1) }
            let d = Fold.glideDuration(hypot(b.0 - a.0, b.1 - a.1))
            #expect(path.last! == b && zip(along, along.dropFirst()).allSatisfy { $0 <= $1 + 1e-9 } && d >= 0.12 && d <= 0.4)
        }
    }

    @Test func glideDurationAndPointCount() {
        #expect(Fold.glideDuration(0) == 0.12 && Fold.glideDuration(5000) == 0.4
                && Fold.glidePath(from: (0, 0), to: (1000, 0)).count == 48 && Fold.glideDuration(-5) == 0.12)
    }

    @Test func glideIsEased() {
        #expect(Fold.ease(0.1) < 0.1 && Fold.ease(0.5) == 0.5 && Fold.ease(0) == 0 && Fold.ease(1) == 1 && Fold.ease(2) == 1)
    }
}
