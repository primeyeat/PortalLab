// SPDX-License-Identifier: GPL-3.0-or-later
import SwiftUI

struct PairArt: View {
  var body: some View {
    Canvas { c, size in
      let k = min(size.width / 340, size.height / 202)
      c.translateBy(x: (size.width - 340 * k) / 2, y: (size.height - 202 * k) / 2)
      c.scaleBy(x: k, y: k)
      let center = CGPoint(x: 172, y: 100)
      let area = Path(CGRect(x: 0, y: 0, width: 340, height: 202))
      c.fill(
        area,
        with: .radialGradient(
          Gradient(colors: [Color.sea.opacity(0.17), Color.sea.opacity(0.035), .clear]),
          center: center, startRadius: 4, endRadius: 165))
      for n in 0..<4 {
        let w = CGFloat(94 + 53 * n)
        let h = w * 0.55
        let ring = Path(ellipseIn: CGRect(x: 166 - w / 2, y: 101 - h / 2, width: w, height: h))
        c.stroke(
          ring, with: .color(Color.sea.opacity(0.18 - Double(n) * 0.024)),
          style: StrokeStyle(lineWidth: 1, dash: n == 2 ? [2, 6] : []))
      }
      func box(
        _ x: CGFloat, _ y: CGFloat, _ w: CGFloat, _ h: CGFloat, _ r: CGFloat, _ fill: Color,
        _ line: Color = .clear
      ) {
        let path = Path(roundedRect: CGRect(x: x, y: y, width: w, height: h), cornerRadius: r)
        c.fill(path, with: .color(fill))
        c.stroke(path, with: .color(line), lineWidth: 1.6)
      }
      func dot(_ x: CGFloat, _ y: CGFloat, _ r: CGFloat, _ fill: Color) {
        c.fill(
          Path(ellipseIn: CGRect(x: x - r, y: y - r, width: r * 2, height: r * 2)),
          with: .color(fill))
      }
      func symbol(_ name: String, _ x: CGFloat, _ y: CGFloat, _ size: CGFloat, _ tint: Color) {
        c.draw(
          Text(Image(systemName: name)).font(.system(size: size, weight: .semibold))
            .foregroundColor(tint), at: CGPoint(x: x, y: y))
      }
      let ink = Color(red: 0.065, green: 0.107, blue: 0.16)
      let teal = Color(red: 0.11, green: 0.27, blue: 0.31)
      box(13, 72, 194, 88, 26, ink, Color.sea.opacity(0.56))
      box(46, 78, 128, 76, 9, Color.canvas, teal)
      box(52, 84, 116, 64, 5, Color.sea.opacity(0.08))
      dot(30, 94, 8, teal)
      dot(30, 94, 5, Color.canvas)
      box(23, 123, 14, 4, 1.8, Color.sea.opacity(0.67))
      box(28, 118, 4, 14, 1.8, Color.sea.opacity(0.67))
      dot(189, 128, 8, teal)
      dot(189, 128, 5, Color.canvas)
      for i in 0..<4 {
        let a = Double(i) * Double.pi / 2
        dot(189 + cos(a) * 7, 94 + sin(a) * 7, 2.4, i == 0 ? Color.honey : Color.sea.opacity(0.76))
      }
      symbol("qrcode", 110, 116, 45, .sea)
      box(247, 23, 75, 137, 19, ink, Color.violet.opacity(0.83))
      box(252, 29, 65, 125, 14, Color.canvas)
      box(272, 33, 24, 5, 2.5, Color.panel)
      symbol("viewfinder", 284, 85, 43, .violet)
      dot(284, 85, 6, .sea)
      box(271, 144, 26, 3, 1.5, Color.subtle.opacity(0.5))
      for i in 0..<5 {
        dot(CGFloat(194 + i * 11), CGFloat(51 - 4 * sin(Double(i) * 0.9)), 1.6, .sea)
      }
      symbol("wifi", 175, 47, 19, .sea)
      symbol("sparkle", 59, 45, 11, .honey)
      symbol("sparkle", 232, 145, 10, .sea)
      dot(222, 88, 2, Color.violet)
      dot(108, 177, 1.9, Color.sea.opacity(0.55))
    }.aspectRatio(340 / 202, contentMode: .fit).accessibilityHidden(true)
  }
}

struct RemoteLanding: View {
  @ObservedObject var link: DeckLink
  let scan: () -> Void
  @State private var help = false
  @Environment(\.dynamicTypeSize) private var textSize
  var body: some View {
    GeometryReader { area in
      let compact = area.size.height < 690 || area.size.width < 380
      ScrollView {
        VStack(alignment: .leading, spacing: compact ? 12 : 18) {
          HStack {
            Image(systemName: "dot.radiowaves.left.and.right").font(.title2.bold()).foregroundStyle(
              Color.sea)
            Text("Portal Lab").font(.title3.bold())
            Text("v1.0").font(.caption.bold()).foregroundStyle(Color.sea)
            Spacer()
            Button {
              help = true
            } label: {
              Image(systemName: "questionmark.circle").font(.title2).foregroundStyle(Color.subtle)
                .frame(width: 44, height: 44)
            }.accessibilityLabel("Setup help")
          }
          if !textSize.isAccessibilitySize && !link.hasPair {
            PairArt().frame(maxHeight: compact ? 82 : 210).frame(maxWidth: .infinity).padding(
              .vertical, -2)
          }
          VStack(alignment: .leading, spacing: 9) {
            Text(
              link.phase == .connecting
                ? "Connecting…" : link.hasPair ? "Reconnect your Deck" : "Pair your Deck"
            )
            .font(.system(.largeTitle, design: .rounded, weight: .bold)).tracking(-1.1)
            Text(
              link.failure
                ?? "Switch figures from your iPhone while the Deck stays plugged into your PS5."
            )
            .font(.body).foregroundStyle(link.failure == nil ? Color.subtle : Color.honey)
            .fixedSize(
              horizontal: false, vertical: true)
          }
          if !textSize.isAccessibilitySize && !link.hasPair {
            VStack(spacing: compact ? 10 : 16) {
              step(
                1, "Open Portal Lab on the Deck",
                "Run bash Start.sh in Deck, then choose a profile.")
              Divider()
              step(
                2, "Tap Phone → Pair iPhone",
                "Keep both devices on the same Wi-Fi. Scan the code in this app.")
            }.panel(compact ? 13 : 17)
          }
          if link.phase == .connecting {
            ProgressView().frame(maxWidth: .infinity, minHeight: 52)
            Button("Cancel") { link.forget() }.frame(maxWidth: .infinity)
          } else {
            Button(action: link.hasPair ? { link.refresh() } : scan) {
              Label(
                link.hasPair ? "Reconnect" : "Scan Deck code",
                systemImage: link.hasPair ? "arrow.clockwise" : "qrcode.viewfinder")
            }.buttonStyle(ActionStyle()).accessibilityIdentifier("scan-deck")
            if link.hasPair {
              Button("Scan a new code", action: scan).frame(maxWidth: .infinity)
            } else {
              Text("Your figure files and progress stay on the Deck.").font(.footnote)
                .foregroundStyle(Color.subtle).frame(maxWidth: .infinity)
            }
          }
        }.padding(.horizontal, compact ? 18 : 22).padding(.top, compact ? 4 : 8).padding(
          .bottom, 24)
      }
    }.sheet(isPresented: $help) { RemoteHelp() }
  }
  private func step(_ n: Int, _ title: String, _ detail: String) -> some View {
    HStack(alignment: .top, spacing: 13) {
      Text(String(n)).font(.system(.subheadline, design: .rounded, weight: .bold)).foregroundStyle(
        Color.sea
      )
      .frame(width: 27, height: 27).background(Color.sea.opacity(0.12), in: Circle())
      VStack(alignment: .leading, spacing: 5) {
        Text(title).font(.headline)
        Text(detail).font(.subheadline).foregroundStyle(Color.subtle).fixedSize(
          horizontal: false, vertical: true)
      }.frame(maxWidth: .infinity, alignment: .leading)
    }
  }
}

struct RemoteHelp: View {
  @Environment(\.dismiss) private var dismiss
  var body: some View {
    NavigationStack {
      List {
        Section("Steam Deck") {
          Text(
            "Build the USB helper as described in the README. In Desktop Mode, open a terminal in Deck and run bash Start.sh. Use bash Start.sh --preview for a practice session without USB."
          )
          Text(
            "Personal and Co-op have separate saves and favorites. Tap Phone, then Pair iPhone. The code is private and expires after three minutes. Use New code to replace a lost pairing."
          )
        }
        Section("Play on PS5") {
          Text(
            "Close the game before starting or stopping USB. Use 02 18 / Auto / FunctionFS. Once the Deck shows USB configured, open the game with the slots empty."
          )
          Text(
            "Select a player and tap a figure when the game asks. Wait for saves on the TV and Deck to finish before switching. Tap Add trap under P1 and P2. Both players share it. Use the circular arrows to switch traps. A swapper needs a top and a bottom for the same player."
          )
        }
        Section("Saves and traps") {
          Text(
            "Use Saved to see working copies for this profile. Choose All games to see every folder. Wait for the TV to finish saving and for the Deck to verify the copy."
          )
          Text(
            "Tap an icon for details. Keep a copy saves exactly what is in the slot. It can’t add a villain the game didn’t save."
          )
          Text(
            "For a new capture, tap the trap and choose the matching label or scan the villain’s name on TV on supported phones. Labels and game saves are separate."
          )
          Text(
            "To recover an older version, close the game, stop USB and tap Saved, then the figure’s info button and History on the Deck. The newer version stays in History."
          )
        }
        Section("If the phone disconnects") {
          Text(
            "Your figures stay in place. Keep the game open, reopen Portal Lab and reconnect. If needed, allow Camera and Local Network for Portal Lab in iPhone Settings. Check that both devices are on the same home Wi-Fi."
          )
          Link("Open app settings", destination: URL(string: UIApplication.openSettingsURLString)!)
        }
        Section("Your collection") {
          Text(
            "The Deck keeps your figures, favorites and saves. Your iPhone receives names and live slot information. No figure files are copied to the phone."
          )
        }
      }.navigationTitle("Setup help").navigationBarTitleDisplayMode(.inline)
        .toolbar { ToolbarItem(placement: .topBarTrailing) { Button("Done") { dismiss() } } }
    }
  }
}
