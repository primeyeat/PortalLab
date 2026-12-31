// SPDX-License-Identifier: GPL-3.0-or-later
import SwiftUI

@main struct PortalApp: App {
  @StateObject private var deck = DeckLink()
  @Environment(\.scenePhase) private var life
  var body: some Scene {
    WindowGroup {
      PlayScreen(link: deck)
        .preferredColorScheme(.dark)
        .tint(.sea)
        .onChange(of: life) { _, value in
          if value == .active { deck.wake() }
          if value == .background { deck.rest() }
        }
    }
  }
}
