// SPDX-License-Identifier: GPL-3.0-or-later
import SwiftUI

struct ArtEntry: Decodable {
  let art: String
  let element: String
  let mode: String
  let boss: String?
}
struct Villain: Decodable, Identifiable {
  let id: String
  let name: String
  let element: String
  let art: String
}

final class PictureCatalog {
  private struct ListData: Decodable {
    let figures: [String: ArtEntry]
    let bosses: [Villain]
    let badges: [String: String]
  }
  static let shared = PictureCatalog()
  private let data: ListData
  private let byName: [String: ArtEntry]
  private let villains: [String: Villain]
  init() {
    let index = Bundle.main.bundleURL.appendingPathComponent("index.json")
    let bytes = (try? Data(contentsOf: index)) ?? Data()
    let table =
      (try? JSONDecoder().decode(ListData.self, from: bytes))
      ?? ListData(figures: [:], bosses: [], badges: [:])
    data = table
    var short = [String: ArtEntry]()
    for key in table.figures.keys.sorted() {
      let name = String(key.dropFirst(2))
      if short[name] == nil { short[name] = table.figures[key] }
    }
    byName = short
    villains = Dictionary(uniqueKeysWithValues: table.bosses.map { ($0.id, $0) })
  }
  static func clean(_ name: String) -> String {
    let lower = name.folding(
      options: [.diacriticInsensitive, .caseInsensitive], locale: Locale(identifier: "en_US_POSIX")
    ).lowercased()
    return String(lower.filter { $0.isASCII && ($0.isNumber || $0.isLetter) })
  }
  func entry(_ game: Int, _ name: String) -> ArtEntry? {
    let key = Self.clean(name)
    return data.figures["\(game)|" + key] ?? byName[key]
  }
  func badge(_ name: String) -> String? { data.badges[Self.clean(name)] }
  func villain(_ id: String?) -> Villain? { id.flatMap { villains[$0] } }
  func choices(_ element: String) -> [Villain] { data.bosses.filter { $0.element == element } }
}

extension DeckFigure {
  var picture: ArtEntry? { PictureCatalog.shared.entry(game, name) }
  func currentBoss(_ progress: SavedFigure?) -> Villain? {
    PictureCatalog.shared.villain(progress?.boss ?? picture?.boss)
  }
  func shownName(_ record: SavedFigure?) -> String {
    if let villain = currentBoss(record) { return villain.name }
    return name
  }
}

struct Portrait: View {
  let art: String?
  let element: String?
  var symbol = "diamond.fill"
  var size: CGFloat = 52
  var framed = true
  private var initials: String? {
    guard let art, art.hasPrefix("villain/") else { return nil }
    let parts = art.dropFirst(8).split(separator: " ").filter { $0.lowercased() != "the" }
    return String(parts.prefix(2).compactMap(\.first)).uppercased()
  }
  var body: some View {
    let tint: Color = initials != nil ? .violet : art == "trap" ? .honey : .sea
    ZStack {
      RoundedRectangle(cornerRadius: size * 0.25).fill(tint.opacity(0.13))
      if let letters = initials {
        Text(letters).font(.system(size: size * 0.36, weight: .bold, design: .rounded))
      } else {
        Image(systemName: symbol).font(.system(size: size * 0.4, weight: .semibold))
      }
    }.foregroundStyle(tint).frame(width: size, height: size)
      .overlay(alignment: .bottomTrailing) {
        if framed, let element {
          Text(String(element.prefix(2)).uppercased()).font(
            .system(size: min(16, max(9, size * 0.2)), weight: .bold)
          )
          .padding(3).foregroundStyle(Color.canvas).background(tint, in: Capsule()).offset(
            x: 2, y: 2)
        }
      }.accessibilityHidden(true)
  }
}
struct DeckArt: View {
  let item: DeckFigure
  let record: SavedFigure?
  var size: CGFloat = 52
  var body: some View {
    Portrait(
      art: item.currentBoss(record)?.art ?? item.picture?.art, element: item.picture?.element,
      symbol: item.symbol, size: size)
  }
}
