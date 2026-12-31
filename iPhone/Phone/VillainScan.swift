import AVFoundation
// SPDX-License-Identifier: GPL-3.0-or-later
import SwiftUI
import VisionKit

/// The accessory receives block writes without a human-readable name. Read
/// a visible title using the iPhone camera, or choose from the matching element.
enum VisibleVillain {
  static func match(_ lines: [String], in candidates: [Villain]) -> Villain? {
    let phrases =
      lines.map { PictureCatalog.clean($0) } + [PictureCatalog.clean(lines.joined(separator: " "))]
    let possibilities = candidates.map { v -> (Villain, String) in
      (
        v,
        PictureCatalog.clean(
          v.name.replacingOccurrences(of: "The ", with: "").replacingOccurrences(
            of: " and ", with: " "))
      )
    }.sorted { $0.1.count > $1.1.count }
    for (v, key) in possibilities {
      let full = PictureCatalog.clean(v.name)
      if !key.isEmpty && phrases.contains(where: { $0.contains(key) || $0.contains(full) }) {
        return v
      }
    }
    return nil
  }
}
struct VillainScan: View {
  @Environment(\.dismiss) private var dismiss
  var candidates: [Villain]
  var choose: (Villain) -> Void
  @State private var found: Villain?
  @State private var enabled = false
  @State private var unavailable = false
  var body: some View {
    NavigationStack {
      ScrollView {
        VStack(alignment: .leading, spacing: 18) {
          Text("Point at the villain’s name on the TV. Keep the letters in view for a moment.")
            .font(.subheadline).foregroundStyle(Color.subtle)
          ZStack {
            RoundedRectangle(cornerRadius: 20).fill(Color.panel)
            if unavailable {
              Text(
                "The camera can’t scan text right now. Close this sheet and tap the matching name."
              )
              .foregroundStyle(Color.honey).padding()
            } else if enabled {
              NameReader(
                candidates: candidates, result: { v in if found == nil { found = v } },
                failed: { unavailable = true })
            } else {
              ProgressView()
            }
          }.frame(height: 250).clipShape(RoundedRectangle(cornerRadius: 20))
          if let found {
            HStack(spacing: 16) {
              Portrait(art: found.art, element: found.element, size: 82)
              Text(found.name).font(.title2.bold())
            }
            Button {
              choose(found)
              dismiss()
            } label: {
              Label("Use this label", systemImage: "checkmark")
            }
            .buttonStyle(ActionStyle())
            Button("Scan again") { self.found = nil }.frame(maxWidth: .infinity)
          } else {
            Text("Looks for matching English names. No image is saved or sent to the Deck.")
              .foregroundStyle(Color.subtle).font(.footnote)
          }
        }.padding(20)
      }.background(Color.canvas.ignoresSafeArea())
        .navigationTitle("Scan villain name").navigationBarTitleDisplayMode(.inline)
        .toolbar { ToolbarItem(placement: .topBarTrailing) { Button("Cancel") { dismiss() } } }
    }
    .task {
      let granted = await AVCaptureDevice.requestAccess(for: .video)
      enabled = granted && DataScannerViewController.isAvailable
      unavailable = !enabled
    }
  }
}

private struct NameReader: UIViewControllerRepresentable {
  let candidates: [Villain]
  let result: (Villain) -> Void
  let failed: () -> Void
  func makeCoordinator() -> Coordinator { Coordinator(self) }
  func makeUIViewController(context: Context) -> DataScannerViewController {
    let vc = DataScannerViewController(
      recognizedDataTypes: [.text(languages: ["en-US"])],
      qualityLevel: .balanced, recognizesMultipleItems: true, isHighFrameRateTrackingEnabled: false,
      isPinchToZoomEnabled: true, isGuidanceEnabled: true, isHighlightingEnabled: true)
    vc.delegate = context.coordinator
    DispatchQueue.main.async { [weak vc] in do { try vc?.startScanning() } catch { failed() } }
    return vc
  }
  func updateUIViewController(_ vc: DataScannerViewController, context: Context) {
    context.coordinator.owner = self
  }
  static func dismantleUIViewController(_ vc: DataScannerViewController, coordinator: Coordinator) {
    vc.stopScanning()
    vc.delegate = nil
  }
  final class Coordinator: NSObject, DataScannerViewControllerDelegate {
    var owner: NameReader
    init(_ value: NameReader) { owner = value }
    @MainActor private func process(_ items: [RecognizedItem]) {
      let lines = items.compactMap { item -> String? in
        if case .text(let block) = item { return block.transcript }
        return nil
      }
      if let value = VisibleVillain.match(lines, in: owner.candidates) { owner.result(value) }
    }
    func dataScanner(
      _ dataScanner: DataScannerViewController, didAdd addedItems: [RecognizedItem],
      allItems: [RecognizedItem]
    ) { process(allItems) }
    func dataScanner(
      _ dataScanner: DataScannerViewController, didUpdate updatedItems: [RecognizedItem],
      allItems: [RecognizedItem]
    ) { process(allItems) }
    func dataScanner(
      _ dataScanner: DataScannerViewController,
      becameUnavailableWithError error: DataScannerViewController.ScanningUnavailable
    ) { owner.failed() }
  }
}
