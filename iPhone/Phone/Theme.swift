import SwiftUI
import UIKit

extension Color {
  static let canvas = Color(red: 0.034, green: 0.049, blue: 0.094)
  static let panel = Color(red: 0.078, green: 0.103, blue: 0.163)
  static let sea = Color(red: 0.38, green: 0.96, blue: 0.80)
  static let violet = Color(red: 0.71, green: 0.62, blue: 1)
  static let honey = Color(red: 1, green: 0.76, blue: 0.39)
  static let subtle = Color(red: 0.64, green: 0.70, blue: 0.80)
}
extension View {
  func panel(_ inset: CGFloat = 16) -> some View {
    self.padding(inset).background(Color.panel, in: RoundedRectangle(cornerRadius: 22))
      .overlay(RoundedRectangle(cornerRadius: 22).stroke(.white.opacity(0.065)))
  }
  func eyebrow() -> some View {
    self.font(.caption2.weight(.bold)).tracking(1.7).textCase(.uppercase).foregroundStyle(
      Color.subtle)
  }
}
struct ActionStyle: ButtonStyle {
  var primary = true
  @Environment(\.isEnabled) var enabled
  func makeBody(configuration: Configuration) -> some View {
    configuration.label.font(.system(.body, design: .rounded, weight: .bold)).frame(
      maxWidth: .infinity
    ).padding(.vertical, 15)
      .foregroundStyle(primary ? Color.canvas : .sea)
      .background(
        primary ? Color.sea : Color.sea.opacity(0.11), in: RoundedRectangle(cornerRadius: 17)
      )
      .opacity(enabled ? (configuration.isPressed ? 0.65 : 1) : 0.42)
  }
}
