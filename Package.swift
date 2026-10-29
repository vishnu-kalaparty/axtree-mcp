// swift-tools-version:5.9
import PackageDescription

let package = Package(
    name: "screen-kit",
    platforms: [.macOS(.v14)],
    products: [
        .library(name: "ScreenRules", targets: ["ScreenRules"]),
        .library(name: "ScreenKit", targets: ["ScreenKit"]),
    ],
    targets: [
        .target(name: "ScreenRules"),
        .target(name: "ScreenKit", dependencies: ["ScreenRules"]),
        .testTarget(name: "ScreenRulesTests", dependencies: ["ScreenRules"]),
    ],
    swiftLanguageVersions: [.v5]
)
