// SPDX-License-Identifier: GPL-3.0-or-later
import SwiftUI

struct PlayScreen: View {
  @ObservedObject var link: DeckLink
  @State private var scan = false
  // The online view is recreated when Wi-Fi reconnects. Keep this session’s
  // selected player and browser position separate from the transport.
  @State private var game = 4
  @State private var category = "All"
  @State private var player = 0
  @State private var query = ""
  var body: some View {
    ZStack {
      Color.canvas.ignoresSafeArea()
      if link.phase == .online {
        LivePortal(link: link, game: $game, category: $category, player: $player, query: $query)
      } else {
        RemoteLanding(link: link, scan: { scan = true })
      }
    }.sheet(isPresented: $scan) {
      PairCamera { code in
        // A new invitation starts a new session. A reconnect keeps the current one.
        game = 4
        player = 0
        category = "All"
        query = ""
        link.pair(code)
      }
    }
    .alert(
      "Portal Lab",
      isPresented: Binding(
        get: { link.note != nil },
        set: { if !$0 { DispatchQueue.main.async { link.note = nil } } })
    ) {
      Button("OK", role: .cancel) {}
    } message: {
      Text(link.note ?? "")
    }
  }
}

private struct Selection: Identifiable {
  let id = UUID()
  let item: DeckFigure?
  let slot: Int
  let player: Int
  let rev: Int
  let old: String
}
extension DeckFigure {
  var symbol: String {
    switch kind {
    case "Trap": return "diamond.inset.filled"
    case "Top": return "square.tophalf.filled"
    case "Bottom": return "square.bottomhalf.filled"
    case "Item": return "shippingbox.fill"
    case "Crystal": return "hexagon.fill"
    case "Vehicle": return "car.fill"
    case "Trap Master": return "shield.lefthalf.filled"
    case "Sensei": return "burst.fill"
    default: return "bolt.fill"
    }
  }
  var hue: Color {
    switch group {
    case "Traps": return .honey
    case "Items": return .pink
    case "Halves": return .violet
    case "Crystals": return .purple
    case "Vehicles": return .cyan
    default: return .sea
    }
  }
}

struct LivePortal: View {
  @ObservedObject var link: DeckLink
  @Binding var game: Int
  @Binding var category: String
  @Binding var player: Int
  @Binding var query: String
  @State private var selection: Selection?
  @State private var detail: DeckFigure?
  @State private var nextAction: Selection?
  @State private var showHelp = false
  @State private var pickingTrap = false
  @State private var chosenTrap: Selection?
  @State private var end = false
  @FocusState private var searching: Bool
  static let games = [
    "All games", "Spyro’s Adventure", "Giants", "SWAP Force", "Trap Team", "SuperChargers",
    "Imaginators",
  ]
  private var gameNames: [String] { Self.games }
  private var selected: [DeckFigure] {
    link.entries.filter { game == 0 || $0.game == game }
  }
  private var filtered: [DeckFigure] {
    let q = query.trimmingCharacters(in: .whitespacesAndNewlines)
    let rows = selected.filter { f in
      let save = link.saved(f.id)
      guard
        category == "All" || category == f.group
          || (category == "Favorites" && link.isStarred(f))
          || (category == "Saved" && (save?.versions ?? 0) > 0)
      else { return false }
      if q.isEmpty { return true }
      if f.name.localizedCaseInsensitiveContains(q) || f.kind.localizedCaseInsensitiveContains(q) {
        return true
      }
      if let label = f.currentBoss(save), label.name.localizedCaseInsensitiveContains(q) {
        return true
      }
      return f.picture?.element.localizedCaseInsensitiveContains(q) == true
    }
    if category == "Saved" {
      return rows.sorted { a, b in
        let t = link.saved(a.id)?.when ?? 0
        let u = link.saved(b.id)?.when ?? 0
        return t == u ? a.id < b.id : t > u
      }
    }
    return rows
  }
  private var classes: [String] {
    let types = Set(selected.map(\.group))
    return ["All", "Saved", "Favorites"]
      + ["Traps", "Figures", "Halves", "Items", "Crystals", "Vehicles"].filter {
        types.contains($0)
      }
  }
  var body: some View {
    VStack(spacing: 0) {
      top
      ScrollViewReader { proxy in
        ScrollView {
          VStack(alignment: .leading, spacing: 15) {
            portal
            HStack {
              Menu {
                ForEach(gameNames.indices, id: \.self) { i in
                  Button {
                    game = i
                    query = ""
                    category = "All"
                  } label: {
                    if i == game {
                      Label(gameNames[i], systemImage: "checkmark")
                    } else {
                      Text(gameNames[i])
                    }
                  }
                }
              } label: {
                HStack(spacing: 7) {
                  Text(gameNames[game]).font(.system(.title2, design: .rounded, weight: .bold))
                    .foregroundStyle(.white)
                  Image(systemName: "chevron.down").font(.subheadline.bold()).foregroundStyle(
                    Color.sea)
                }.frame(minHeight: 38)
              }.accessibilityLabel("Game folder, " + gameNames[game])
              Spacer()
              Text("\(filtered.count) of \(link.entries.count)").font(.caption.monospacedDigit())
                .foregroundStyle(Color.subtle)
            }
            search.id("find")
            filters
            collection
          }.padding(.horizontal, 18).padding(.bottom, 38)
        }.scrollDismissesKeyboard(.interactively)
          .onChange(of: searching) { _, active in
            if active { withAnimation { proxy.scrollTo("find", anchor: .top) } }
          }
      }
    }
    .onAppear {
      if game != 0 && !link.entries.contains(where: { $0.game == game }) {
        game = 0
        category = "All"
      }
    }
    .sheet(
      item: $detail,
      onDismiss: {
        guard let a = nextAction else { return }
        nextAction = nil
        guard a.rev == link.state.rev else {
          link.note = "The portal changed. Try again."
          return
        }
        if let f = a.item { choose(f) } else { selection = a }
      }
    ) { f in
      FigureDetails(link: link, item: f, player: player) { active, rev in
        let slot = active.map { $0 == 2 || $0 == 3 ? $0 - 2 : $0 } ?? f.target(player)
        nextAction = Selection(
          item: active == nil ? f : nil, slot: slot, player: player, rev: rev, old: names(slot))
      }
    }
    .sheet(
      isPresented: $pickingTrap,
      onDismiss: {
        guard let action = chosenTrap, let f = action.item else { return }
        chosenTrap = nil
        guard action.rev == link.state.rev, link.canChange else {
          link.note =
            link.state.gate.isEmpty ? "The portal changed. Pick the trap again." : link.state.gate
          return
        }
        // Use the ordinary placement path, including confirmation for replacements.
        // Neither the selected player nor the main library filter changes.
        choose(f)
      }
    ) {
      TrapChooser(link: link) { f in
        chosenTrap = Selection(item: f, slot: 4, player: player, rev: link.state.rev, old: names(4))
        pickingTrap = false
      }
    }
    .sheet(isPresented: $showHelp) { RemoteHelp() }
    .confirmationDialog("Disconnect iPhone?", isPresented: $end, titleVisibility: .visible) {
      Button("Disconnect", role: .destructive) { link.forget() }
      Button("Cancel", role: .cancel) {}
    } message: {
      Text(
        "The Deck keeps USB running and leaves all figures in place. To connect again, get a new code."
      )
    }
    .alert(item: $selection) { a in
      Alert(
        title: Text(a.item == nil ? "Remove \(a.old)?" : "Switch to \(a.item!.name)?"),
        message: Text(
          (a.item == nil ? "" : "This replaces \(a.old). ") + "Wait for the game to finish saving."),
        primaryButton: .default(
          Text(a.item == nil ? "Remove" : "Switch"),
          action: {
            if let f = a.item {
              link.place(f.id, player: a.player, rev: a.rev)
            } else {
              link.remove(a.slot, rev: a.rev)
            }
          }), secondaryButton: .cancel())
    }
    .sensoryFeedback(.selection, trigger: link.state.slots)
  }
  private var top: some View {
    HStack(spacing: 10) {
      VStack(alignment: .leading, spacing: 5) {
        HStack(spacing: 6) {
          Circle().fill(link.state.preview ? Color.honey : Color.sea).frame(width: 7, height: 7)
          Text(link.state.preview ? "Preview" : link.state.profile + "  ·  Deck").font(
            .caption.weight(.semibold)
          )
          .foregroundStyle(link.state.preview ? Color.honey : Color.sea)
          if !link.state.preview {
            Text("·  " + link.state.status).font(.caption).foregroundStyle(Color.subtle)
          }
        }
        HStack(alignment: .firstTextBaseline, spacing: 9) {
          Text("Portal Lab").font(.system(.title, design: .rounded, weight: .bold)).tracking(-0.9)
          Text("v1.0").font(.caption.weight(.bold)).foregroundStyle(Color.sea)
        }
      }
      Spacer()
      if link.pending || link.state.saving || link.state.busy { ProgressView().tint(Color.sea) }
      Menu {
        Button {
          showHelp = true
        } label: {
          Label("Setup help", systemImage: "questionmark.circle")
        }
        Button(role: .destructive) {
          end = true
        } label: {
          Label("Disconnect iPhone", systemImage: "wifi.slash")
        }
      } label: {
        Image(systemName: "ellipsis.circle").font(.title2).foregroundStyle(Color.subtle).frame(
          width: 44, height: 44)
      }.accessibilityLabel("Connection options")
    }.padding(.horizontal, 20).padding(.vertical, 12)
  }
  private var portal: some View {
    VStack(alignment: .leading, spacing: 12) {
      HStack(spacing: 9) {
        playerSlot(0)
        playerSlot(1)
      }
      ForEach([4, 5, 6], id: \.self) { i in
        if let f = link.figure(i) {
          HStack(spacing: 10) {
            Button {
              detail = f
            } label: {
              HStack(spacing: 11) {
                DeckArt(item: f, record: link.saved(f.id), size: 44)
                VStack(alignment: .leading, spacing: 4) {
                  Text(f.shownName(link.saved(f.id))).font(.subheadline.weight(.semibold))
                    .lineLimit(1)
                  Text(accessoryText(f, i)).font(.caption).foregroundStyle(
                    link.saved(f.id)?.confirm == true ? Color.honey : Color.subtle
                  ).lineLimit(2)
                }
                Spacer(minLength: 0)
                Image(systemName: "chevron.right").font(.caption.bold()).foregroundStyle(
                  Color.subtle)
              }.contentShape(Rectangle()).padding(.vertical, 8)
            }.buttonStyle(.plain).accessibilityLabel("Details for placed " + f.name)
            if i == 4 {
              Button {
                openTraps()
              } label: {
                Image(systemName: "arrow.triangle.2.circlepath").font(.body.weight(.semibold))
                  .foregroundStyle(Color.honey).frame(width: 44, height: 44).contentShape(
                    Rectangle())
              }.buttonStyle(.plain).accessibilityLabel("Switch trap")
            }
            remove(i, name: f.name)
          }.padding(.horizontal, 11).background(Color.panel, in: RoundedRectangle(cornerRadius: 14))
        } else if i == 4 {
          Button {
            openTraps()
          } label: {
            HStack(spacing: 12) {
              Image(systemName: "diamond.inset.filled").font(.title3.weight(.semibold))
                .foregroundStyle(Color.honey).frame(width: 38, height: 38)
                .background(Color.honey.opacity(0.13), in: Circle())
              VStack(alignment: .leading, spacing: 2) {
                Text("Add trap").font(.system(.headline, design: .rounded, weight: .bold))
                  .foregroundStyle(Color.honey)
                Text("Shared by P1 and P2").font(.caption).foregroundStyle(Color.subtle)
              }
              Spacer(minLength: 4)
              Image(systemName: "plus.circle.fill").font(.title2).foregroundStyle(Color.honey)
            }
            .padding(.leading, 12).padding(.trailing, 16).padding(.vertical, 10)
            .frame(maxWidth: .infinity, minHeight: 62).contentShape(Rectangle())
            .background(Color.honey.opacity(0.075), in: RoundedRectangle(cornerRadius: 17))
            .overlay(
              RoundedRectangle(cornerRadius: 17).stroke(Color.honey.opacity(0.38), lineWidth: 1))
          }.buttonStyle(.plain).accessibilityLabel("Add trap")
            .accessibilityHint("Choose a shared trap without replacing either player.")
        }
      }
      HStack(spacing: 7) {
        Image(
          systemName: link.state.saving
            ? "clock" : !link.state.gate.isEmpty ? "info.circle" : "arrow.left.arrow.right")
        Text(hint).font(.footnote.weight(.medium)).fixedSize(horizontal: false, vertical: true)
        Spacer(minLength: 0)
      }.foregroundStyle(link.state.gate.isEmpty ? Color.subtle : Color.honey)
    }
  }
  private func openTraps() {
    searching = false
    chosenTrap = nil
    pickingTrap = true
  }
  private func accessoryText(_ f: DeckFigure, _ i: Int) -> String {
    let record = link.saved(f.id)
    if record?.confirm == true { return "Saved  ·  Tap to check the villain" }
    if f.currentBoss(record) != nil { return f.name }
    if link.state.preview && f.kind == "Trap" { return "Trap  ·  Choose a villain" }
    let count = link.state.updates[i]
    if count > 0 && link.state.checked[i] { return "Saved  ·  " + String(count) + " writes" }
    if count > 0 { return "Checking save…" }
    return f.kind + "  ·  " + ((record?.versions ?? 0) > 0 ? "Saved copy" : "No new writes")
  }
  private var hint: String {
    if !link.state.gate.isEmpty { return link.state.gate }
    if link.state.preview { return "Preview only. Your choices won’t reach the PS5." }
    if link.figure(player)?.kind == "Top" && link.figure(player + 2) == nil {
      return "Choose a bottom for Player \(player+1)."
    }
    if let f = link.figure(player), let save = link.saved(f.id),
      save.versions > 0 && link.state.checked[player]
    {
      return "P\(player+1) saved on Deck. Wait for the TV before switching."
    }
    return "Selecting for P\(player+1). Wait for saves before switching."
  }
  private func playerSlot(_ i: Int) -> some View {
    let active = player == i
    let color: Color = i == 0 ? .sea : .violet
    let f = link.figure(i)
    let bottom = link.figure(i + 2)
    let title = names(i)
    return VStack(alignment: .leading, spacing: 0) {
      HStack(spacing: 2) {
        Button {
          player = i
        } label: {
          HStack(spacing: 5) {
            Image(systemName: active ? "checkmark.circle.fill" : "circle")
            Text("P\(i+1)").font(.subheadline.weight(.semibold))
            Spacer(minLength: 0)
          }.foregroundStyle(active ? color : Color.subtle).frame(height: 44).contentShape(
            Rectangle())
        }.buttonStyle(.plain).accessibilityLabel("Select player \(i+1)").accessibilityAddTraits(
          active ? .isSelected : [])
        if f != nil || bottom != nil { remove(i, name: title) }
      }
      Button {
        player = i
        if let tapped = f ?? bottom { detail = tapped }
      } label: {
        HStack(spacing: 7) {
          if let f { DeckArt(item: f, record: link.saved(f.id), size: 39) }
          VStack(alignment: .leading, spacing: 5) {
            Text(title).font(.system(.headline, design: .rounded, weight: .bold)).lineLimit(2)
              .minimumScaleFactor(0.82)
              .frame(maxWidth: .infinity, alignment: .leading).foregroundStyle(
                f == nil && bottom == nil ? Color.subtle : .white)
            Text(
              f == nil && bottom == nil
                ? (active ? "Choose below" : "Tap to select") : playerState(i)
            )
            .font(.caption.weight(.medium)).foregroundStyle(active ? color : Color.subtle)
            .lineLimit(1)
          }
        }.frame(maxWidth: .infinity, minHeight: 55, alignment: .topLeading).contentShape(
          Rectangle())
      }.buttonStyle(.plain).accessibilityLabel(
        f.map { "Details for seated " + $0.name } ?? "Choose player " + String(i + 1))
    }.padding(.leading, 13).padding(.trailing, 5).padding(.bottom, 10).frame(
      maxWidth: .infinity, alignment: .topLeading
    )
    .background(active ? color.opacity(0.11) : Color.panel, in: RoundedRectangle(cornerRadius: 18))
    .overlay(
      RoundedRectangle(cornerRadius: 18).stroke(
        active ? color.opacity(0.66) : .white.opacity(0.06), lineWidth: 1))
  }
  private func playerState(_ i: Int) -> String {
    if link.state.updates[i] > 0 && link.state.checked[i] { return "Saved" }
    return link.state.phases[i].isEmpty ? link.state.phases[i + 2] : link.state.phases[i]
  }
  private func names(_ i: Int) -> String {
    let f = link.figure(i)
    if i < 2, let other = link.figure(i + 2) {
      return (f?.name.replacingOccurrences(of: " Top", with: "") ?? "?") + " + "
        + other.name.replacingOccurrences(of: " Bottom", with: "")
    }
    return f?.name ?? "Empty"
  }
  private func remove(_ i: Int, name: String) -> some View {
    Button {
      selection = Selection(item: nil, slot: i, player: player, rev: link.state.rev, old: name)
    } label: {
      Image(systemName: "minus.circle").font(.body.weight(.medium)).foregroundStyle(Color.subtle)
        .frame(width: 44, height: 44).contentShape(Rectangle())
    }.buttonStyle(.plain).accessibilityLabel("Remove " + name).disabled(!link.canChange)
  }
  private var search: some View {
    HStack(spacing: 10) {
      Image(systemName: "magnifyingglass").foregroundStyle(Color.subtle)
      TextField("Search the Deck", text: $query).focused($searching).autocorrectionDisabled()
        .textInputAutocapitalization(.never).submitLabel(.done).onSubmit { searching = false }
      if !query.isEmpty {
        Button {
          query = ""
        } label: {
          Image(systemName: "xmark.circle.fill").foregroundStyle(Color.subtle)
        }.accessibilityLabel("Clear search")
      }
    }.padding(.horizontal, 14).frame(height: 47).background(
      Color.panel, in: RoundedRectangle(cornerRadius: 15))
  }
  private var filters: some View {
    ScrollView(.horizontal, showsIndicators: false) {
      HStack(spacing: 8) {
        ForEach(classes, id: \.self) { c in
          Button {
            category = c
          } label: {
            HStack(spacing: 5) {
              if c == "Favorites" { Image(systemName: "star.fill").font(.caption2) }
              Text(c)
            }.font(.subheadline.weight(.semibold)).padding(.horizontal, 15).frame(height: 36)
              .foregroundStyle(category == c ? Color.canvas : Color.subtle)
              .background(category == c ? Color.sea : Color.panel, in: Capsule())
          }.buttonStyle(.plain).accessibilityAddTraits(c == category ? .isSelected : [])
        }
      }
    }
  }
  @ViewBuilder private var collection: some View {
    let visible = filtered
    if visible.isEmpty {
      ContentUnavailableView(
        category == "Favorites"
          ? "No favorites here" : category == "Saved" ? "No saves in this folder" : "No matches",
        systemImage: category == "Favorites"
          ? "star" : category == "Saved" ? "tray" : "magnifyingglass",
        description: Text(
          category == "Favorites"
            ? "Star a figure in this folder for quick access."
            : category == "Saved"
              ? (link.state.preview
                ? "Preview leaves your saved copies untouched."
                : "The Deck saves figures when the game writes. Try All games to see other saves.")
              : "Try another name or choose All games."))
    } else {
      LazyVStack(spacing: 0) {
        ForEach(visible) { f in
          row(f)
          if f.id != visible.last?.id { Divider().padding(.leading, 76) }
        }
      }.background(Color.panel, in: RoundedRectangle(cornerRadius: 21))
    }
  }
  private func row(_ f: DeckFigure) -> some View {
    let selected = link.state.slots.firstIndex(of: f.id)
    let loved = link.isStarred(f)
    let record = link.saved(f.id)
    let boss = f.currentBoss(record)
    return HStack(spacing: 0) {
      Button {
        detail = f
      } label: {
        DeckArt(item: f, record: record, size: 52).padding(.leading, 12).padding(.trailing, 13)
          .padding(.vertical, 11).contentShape(Rectangle())
      }.buttonStyle(.plain).accessibilityLabel("Details for " + f.name)
      Button {
        choose(f)
      } label: {
        HStack(spacing: 6) {
          VStack(alignment: .leading, spacing: 4) {
            Text(boss?.name ?? f.name).font(.headline).foregroundStyle(.white).lineLimit(2)
              .multilineTextAlignment(.leading)
            HStack(spacing: 4) {
              if record?.error == true {
                Image(systemName: "exclamationmark.triangle.fill").foregroundStyle(Color.honey)
              } else if (record?.versions ?? 0) > 0 {
                Image(systemName: "checkmark.circle.fill").foregroundStyle(Color.sea)
              }
              Text(subtitle(f, selected, boss)).lineLimit(2).multilineTextAlignment(.leading)
            }.font(.caption).foregroundStyle(selected == nil ? Color.subtle : Color.sea)
          }
          Spacer(minLength: 1)
          Image(systemName: selected == nil ? "plus.circle" : "checkmark.circle.fill").font(.title3)
            .foregroundStyle(
              selected != nil
                ? Color.sea
                : (link.canChange ? Color.sea.opacity(0.78) : Color.subtle.opacity(0.44)))
        }.padding(.vertical, 10).frame(minHeight: 60).contentShape(Rectangle())
      }.buttonStyle(.plain).disabled(!link.canChange || selected != nil || record?.error == true)
        .accessibilityLabel(selected == nil ? "Place " + f.name : f.name + " on portal")
      Button {
        link.star(f)
      } label: {
        Image(systemName: loved ? "star.fill" : "star").font(.body)
          .foregroundStyle(loved ? Color.honey : Color.subtle.opacity(0.78)).frame(
            width: 47, height: 50
          ).contentShape(Rectangle())
      }.buttonStyle(.plain).disabled(link.pending).accessibilityLabel(
        (loved ? "Unstar " : "Star ") + f.name)
    }
  }
  private func subtitle(_ f: DeckFigure, _ selected: Int?, _ boss: Villain?) -> String {
    if let selected { return statusFor(selected) }
    if boss != nil && f.picture?.boss == nil { return f.name }
    var parts = [String]()
    if let element = f.picture?.element, element != "Unknown", element != "Magic Item" {
      parts.append(element)
    }
    parts.append(boss == nil ? f.kind : "Villain trap")
    if game == 0 { parts.append(gameNames[f.game]) }
    return parts.joined(separator: " · ")
  }
  private func statusFor(_ i: Int) -> String {
    ["Player 1", "Player 2", "P1 bottom", "P2 bottom", "Trap", "Item", "Vehicle"][i] + " · "
      + link.state.phases[i]
  }
  private func choose(_ f: DeckFigure) {
    searching = false
    let i = f.target(player)
    if f.kind == "Bottom" && link.figure(player)?.kind != "Top" {
      link.note = "Choose a top for Player \(player+1) first."
      return
    }
    if link.figure(i) != nil || (i < 2 && link.figure(i + 2) != nil) {
      selection = Selection(item: f, slot: i, player: player, rev: link.state.rev, old: names(i))
    } else {
      link.place(f.id, player: player, rev: link.state.rev)
    }
  }
}

/// The two players share a single trap on the Deck. The main library keeps
/// its search, game folder and filters when this picker closes.
private struct TrapChooser: View {
  @ObservedObject var link: DeckLink
  let pick: (DeckFigure) -> Void
  @Environment(\.dismiss) private var dismiss
  @State private var query = ""
  @State private var scope = "All"
  private var traps: [DeckFigure] { link.entries.filter { $0.kind == "Trap" } }
  private var results: [DeckFigure] {
    let q = PictureCatalog.clean(query)
    return traps.filter { trap in
      let record = link.saved(trap.id)
      if scope == "Saved" && (record?.versions ?? 0) < 1 { return false }
      if scope == "Favorites" && !link.isStarred(trap) { return false }
      if q.isEmpty { return true }
      let fields = [trap.name, trap.picture?.element ?? "", trap.currentBoss(record)?.name ?? ""]
      return fields.contains { PictureCatalog.clean($0).contains(q) }
    }
  }
  var body: some View {
    NavigationStack {
      VStack(spacing: 13) {
        HStack(spacing: 10) {
          Image(systemName: "magnifyingglass").foregroundStyle(Color.subtle)
          TextField("Trap, element or villain", text: $query).textInputAutocapitalization(.never)
            .autocorrectionDisabled().submitLabel(.done)
          if !query.isEmpty {
            Button {
              query = ""
            } label: {
              Image(systemName: "xmark.circle.fill").foregroundStyle(Color.subtle)
            }
            .accessibilityLabel("Clear trap search")
          }
        }.padding(.horizontal, 14).frame(height: 46).background(
          Color.panel, in: RoundedRectangle(cornerRadius: 14))
        Picker("Trap filter", selection: $scope) {
          ForEach(["All", "Saved", "Favorites"], id: \.self) { Text($0).tag($0) }
        }.pickerStyle(.segmented)
        HStack(spacing: 7) {
          Image(systemName: "diamond.inset.filled").foregroundStyle(Color.honey)
          Text(link.state.gate.isEmpty ? "Shared by P1 and P2" : link.state.gate)
            .font(.footnote.weight(.medium)).foregroundStyle(
              link.state.gate.isEmpty ? Color.subtle : Color.honey
            )
            .fixedSize(horizontal: false, vertical: true)
          Spacer(minLength: 4)
          Text(String(results.count)).monospacedDigit().foregroundStyle(Color.subtle).font(
            .footnote)
        }
        let visible = results
        if visible.isEmpty {
          ContentUnavailableView(
            "No traps found", systemImage: "diamond",
            description: Text(
              traps.isEmpty
                ? "There are no traps in the Deck library." : "Try another name or tap All."))
        } else {
          ScrollView {
            LazyVStack(spacing: 0) {
              ForEach(visible) { f in
                option(f)
                if f.id != visible.last?.id { Divider().padding(.leading, 76) }
              }
            }.background(Color.panel, in: RoundedRectangle(cornerRadius: 19)).padding(.bottom, 20)
          }.scrollDismissesKeyboard(.interactively)
        }
      }.padding(.horizontal, 17).padding(.top, 8).background(Color.canvas.ignoresSafeArea())
        .navigationTitle(link.figure(4) == nil ? "Choose a trap" : "Switch trap")
        .navigationBarTitleDisplayMode(.inline)
        .toolbar { ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } } }
    }.presentationDragIndicator(.visible)
  }
  private func option(_ f: DeckFigure) -> some View {
    let record = link.saved(f.id)
    let boss = f.currentBoss(record)
    let current = link.figure(4)?.id == f.id
    let element = f.picture?.element ?? "Trap"
    let available = link.canChange && !current && record?.error != true
    let title = boss?.name ?? f.name
    return Button {
      guard available else { return }
      pick(f)
    } label: {
      HStack(spacing: 12) {
        DeckArt(item: f, record: record, size: 51)
        VStack(alignment: .leading, spacing: 4) {
          Text(title).font(.system(.headline, design: .rounded, weight: .semibold)).foregroundStyle(
            Color.white
          ).lineLimit(2)
          HStack(spacing: 5) {
            if link.isStarred(f) { Image(systemName: "star.fill").foregroundStyle(Color.honey) }
            if record?.error == true {
              Image(systemName: "exclamationmark.triangle.fill").foregroundStyle(Color.honey)
            } else if (record?.versions ?? 0) > 0 {
              Image(systemName: "checkmark.circle.fill").foregroundStyle(Color.sea)
            }
            Text(
              boss != nil && f.picture?.boss == nil
                ? f.name : element + (boss == nil ? " trap" : " · Villain trap")
            )
            .lineLimit(2)
          }.font(.caption).foregroundStyle(Color.subtle)
          if record?.confirm == true {
            Text("Check villain").font(.caption).foregroundStyle(Color.honey)
          }
        }
        Spacer(minLength: 0)
        Image(systemName: current ? "checkmark.circle.fill" : "plus.circle").font(.title3)
          .foregroundStyle(current ? Color.sea : available ? Color.honey : Color.subtle)
      }.multilineTextAlignment(.leading).padding(.horizontal, 13).padding(.vertical, 11)
        .frame(maxWidth: .infinity, minHeight: 70).contentShape(Rectangle())
    }.buttonStyle(.plain).disabled(!available)
      .accessibilityLabel((current ? "Current trap " : "Choose trap ") + f.name)
      .accessibilityValue(boss?.name ?? element)
  }
}
