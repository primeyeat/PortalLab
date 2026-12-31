// SPDX-License-Identifier: GPL-3.0-or-later
import SwiftUI
import VisionKit

struct FigureDetails: View {
  @ObservedObject var link: DeckLink
  @Environment(\.dismiss) private var dismiss
  let item: DeckFigure
  let player: Int
  let act: (Int?, Int) -> Void
  private var targetName: String {
    ["Player 1", "Player 2", "P1 bottom", "P2 bottom", "Trap", "Item", "Vehicle"][
      item.target(player)]
  }
  @State private var readingName = false
  @State private var scanRevision = 0
  @State private var issue: String?
  @State private var checking = false
  @State private var savedMessage: String?
  private var record: SavedFigure? { link.saved(item.id) }
  private var activeSlot: Int? { link.state.slots.firstIndex(of: item.id) }
  private var boss: Villain? { item.currentBoss(record) }
  private var editable: Bool {
    link.canLabel
      && (link.state.preview || (record?.versions ?? 0) > 0 || item.picture?.boss != nil)
  }
  private var writeCount: Int { activeSlot.map { link.state.updates[$0] } ?? 0 }
  var body: some View {
    NavigationStack {
      ScrollView {
        VStack(spacing: 18) {
          DeckArt(item: item, record: record, size: 181)
          VStack(spacing: 6) {
            Text(item.shownName(record)).font(.system(.title2, design: .rounded, weight: .bold))
              .multilineTextAlignment(.center)
            if let boss, boss.name != item.name {
              Text(item.name).foregroundStyle(Color.subtle).font(.subheadline)
            }
            Text(
              [item.picture?.element, item.kind, LivePortal.games[item.game]].compactMap { $0 }
                .joined(separator: "  ·  ")
            )
            .foregroundStyle(Color.sea).font(.footnote.weight(.medium)).multilineTextAlignment(
              .center)
          }
          Button {
            act(activeSlot, link.state.rev)
            dismiss()
          } label: {
            Label(
              activeSlot == nil ? "Place · " + targetName : "Remove from portal",
              systemImage: activeSlot == nil ? "plus.circle.fill" : "minus.circle")
          }.buttonStyle(ActionStyle(primary: activeSlot == nil)).disabled(
            !link.canChange || record?.error == true)
          if !link.state.gate.isEmpty && (item.kind != "Trap" || !editable) {
            Text(link.state.gate).foregroundStyle(Color.honey).font(.footnote)
          }
          if item.kind == "Trap" { villainCard }
          saveCard
          if let issue { Text(issue).foregroundStyle(Color.honey).font(.footnote) }
        }.padding(.horizontal, 18).padding(.bottom, 35).padding(.top, 8)
      }.background(Color.canvas.ignoresSafeArea())
        .navigationTitle(item.kind == "Trap" ? "Trap details" : "Figure details")
        .navigationBarTitleDisplayMode(.inline)
        .toolbar {
          ToolbarItem(placement: .topBarLeading) {
            Button {
              link.star(item)
            } label: {
              Image(systemName: link.isStarred(item) ? "star.fill" : "star")
            }
            .foregroundStyle(Color.honey).disabled(link.pending).accessibilityLabel(
              "Toggle favorite")
          }
          ToolbarItem(placement: .topBarTrailing) { Button("Done") { dismiss() } }
        }
    }
    .sheet(isPresented: $readingName) {
      VillainScan(candidates: PictureCatalog.shared.choices(item.picture?.element ?? "")) { boss in
        link.label(item.id, boss: boss.id, rev: scanRevision)
      }
    }
    .onChange(of: link.state.rev) { _, _ in
      if checking && !link.pending && !link.state.saving {
        checking = false
        if let slot = activeSlot, link.state.checked[slot], link.state.gate.isEmpty,
          link.note == nil, (record?.versions ?? 0) > 0
        {
          savedMessage = "The Deck verified your working copy."
        } else {
          savedMessage = nil
          issue =
            link.note
            ?? (link.state.gate.isEmpty ? "Check this save on the Deck." : link.state.gate)
        }
      }
    }
  }

  private var saveCard: some View {
    VStack(alignment: .leading, spacing: 11) {
      Label("Saves  ·  " + link.state.profile, systemImage: "square.and.arrow.down")
        .font(.headline)
      if let record, record.versions > 0 {
        HStack {
          Text(record.date.formatted(date: .abbreviated, time: .shortened))
          Spacer()
          Text(record.versions == 1 ? "1 version" : "\(record.versions) versions")
        }.font(.footnote.weight(.medium)).foregroundStyle(Color.sea)
      }
      if link.state.preview {
        Text("Preview leaves your saved figures untouched.").font(.subheadline).foregroundStyle(
          Color.subtle)
      } else {
        if activeSlot != nil {
          if link.state.saving {
            Label("Waiting for a verified copy…", systemImage: "hourglass").foregroundStyle(
              Color.honey)
          } else if writeCount > 0 {
            Label("\(writeCount) writes since placement", systemImage: "checkmark.circle.fill")
              .foregroundStyle(Color.sea)
          } else {
            Text(
              "No game writes since placement. Keeping a copy saves the current contents, even if they’re empty."
            ).foregroundStyle(Color.subtle)
          }
          Button {
            issue = nil
            checking = true
            savedMessage = nil
            link.keep(item.id, rev: link.state.rev)
          } label: {
            Label("Keep a copy", systemImage: "square.and.arrow.down")
          }
          .buttonStyle(ActionStyle(primary: false)).disabled(
            !link.canChange || activeSlot.map { !link.state.checked[$0] } != false)
        } else {
          Text(
            (record?.versions ?? 0) > 0
              ? "Place this figure to resume the latest saved copy."
              : "The Deck saves changes automatically when the game writes to this figure."
          ).foregroundStyle(Color.subtle)
        }
        if let savedMessage { Text(savedMessage).foregroundStyle(Color.sea) }
        Text("Tap the icon’s info button on your Deck to open History.").font(.footnote)
          .foregroundStyle(
            Color.subtle)
      }
    }.font(.subheadline).frame(maxWidth: .infinity, alignment: .leading).panel(16)
  }
  private var villainCard: some View {
    let options = PictureCatalog.shared.choices(item.picture?.element ?? "")
    return VStack(alignment: .leading, spacing: 12) {
      HStack {
        Text("Villain label").font(.headline)
        Spacer()
        if record?.confirm == true {
          Text("Check name").font(.caption.weight(.bold)).foregroundStyle(Color.honey)
        }
      }
      Text(
        link.state.preview
          ? "Preview a villain here. This choice lasts until you exit preview."
          : "Choose who the TV shows. This labels your trap on the Deck. The game controls who is actually inside."
      )
      .font(.footnote).foregroundStyle(Color.subtle).fixedSize(horizontal: false, vertical: true)
      if !editable && !link.state.preview && !link.pending {
        Text(
          !link.state.gate.isEmpty
            ? link.state.gate : "Choose a label once the game has saved the trap."
        ).foregroundStyle(Color.honey).font(.footnote)
      }
      if !options.isEmpty {
        if DataScannerViewController.isSupported {
          Button {
            scanRevision = link.state.rev
            readingName = true
          } label: {
            Label("Scan name on TV", systemImage: "text.viewfinder").frame(
              maxWidth: .infinity, minHeight: 44)
          }.disabled(!editable)
        }
        LazyVGrid(
          columns: [GridItem(.adaptive(minimum: 83), spacing: 9)], alignment: .leading, spacing: 11
        ) {
          ForEach(options) { option in
            Button {
              link.label(item.id, boss: option.id, rev: link.state.rev)
            } label: {
              VStack(spacing: 6) {
                Portrait(
                  art: option.art, element: nil, size: 74,
                  framed: false
                )
                .overlay(alignment: .topTrailing) {
                  if option.id == boss?.id {
                    Image(systemName: "checkmark.circle.fill").foregroundStyle(
                      Color.canvas, Color.sea
                    ).font(.title3).offset(x: 3, y: -3)
                  }
                }
                Text(option.name).font(.caption.weight(.semibold))
                  .foregroundStyle(option.id == boss?.id ? Color.sea : Color.white)
                  .multilineTextAlignment(.center).lineLimit(2, reservesSpace: true)
                  .minimumScaleFactor(0.82)
              }.frame(maxWidth: .infinity)
            }.buttonStyle(.plain).disabled(!editable).accessibilityLabel("Label as " + option.name)
          }
        }
        Button {
          link.label(item.id, boss: "", rev: link.state.rev)
        } label: {
          Label("Clear the villain label", systemImage: "diamond").font(
            .subheadline.weight(.medium)
          )
          .frame(maxWidth: .infinity, minHeight: 44)
        }.disabled(!editable)
      }
    }.panel(16)
  }
}
