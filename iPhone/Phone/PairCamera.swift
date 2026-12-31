// SPDX-License-Identifier: GPL-3.0-or-later
import AVFoundation
import SwiftUI

struct PairCamera: View {
  @Environment(\.dismiss) private var dismiss
  @State private var noCamera = false
  @State private var authorized = false
  @State private var error: String?
  @State private var accepted = false
  let finish: (String) -> Void
  private func take(_ text: String) {
    guard !accepted else { return }
    guard Invitation(text) != nil else {
      error = "That isn’t a Portal Lab pairing code."
      return
    }
    accepted = true
    dismiss()
    finish(text)
  }
  var body: some View {
    NavigationStack {
      ZStack {
        Color.canvas.ignoresSafeArea()
        ScrollView {
          VStack(alignment: .leading, spacing: 22) {
            Text("Scan Deck code").font(.system(.largeTitle, design: .rounded, weight: .bold))
            Text("On the Deck, tap Phone, then Pair iPhone. Center the square here.")
              .foregroundStyle(Color.subtle)
            ZStack {
              RoundedRectangle(cornerRadius: 30).fill(Color.panel)
              if authorized && !noCamera {
                CameraPreview(onCode: take, unavailable: { noCamera = true })
                  .clipShape(RoundedRectangle(cornerRadius: 30))
              } else if noCamera {
                VStack(spacing: 16) {
                  Image(systemName: "camera.fill").font(.largeTitle).foregroundStyle(Color.sea)
                  Text("Camera unavailable").font(.headline)
                  Text("Allow Camera in iPhone Settings, then scan again.").font(
                    .subheadline
                  )
                  .foregroundStyle(Color.subtle).multilineTextAlignment(.center)
                  Button("Open Settings") {
                    if let url = URL(string: UIApplication.openSettingsURLString) {
                      UIApplication.shared.open(url)
                    }
                  }.foregroundStyle(Color.sea)
                }.padding(30)
              } else {
                ProgressView()
              }
            }.aspectRatio(1, contentMode: .fit)
              .overlay(
                RoundedRectangle(cornerRadius: 30).stroke(Color.sea.opacity(0.65), lineWidth: 2)
              )
              .clipped()
            if let error {
              Text(error).font(.footnote.weight(.medium)).foregroundStyle(Color.honey)
            }
            Text("Keep the pairing code private. It expires in three minutes.")
              .foregroundStyle(Color.subtle).font(.footnote)
          }.padding(22)
        }
      }.toolbar {
        ToolbarItem(placement: .topBarTrailing) { Button("Cancel") { dismiss() } }
      }
    }
    .task {
      let status = AVCaptureDevice.authorizationStatus(for: .video)
      let granted: Bool
      if status == .notDetermined {
        granted = await AVCaptureDevice.requestAccess(for: .video)
      } else {
        granted = status == .authorized
      }
      noCamera = !granted
      authorized = granted
    }
  }
}
private struct CameraPreview: UIViewControllerRepresentable {
  let onCode: (String) -> Void
  let unavailable: () -> Void
  func makeUIViewController(context: Context) -> ScannerController {
    let x = ScannerController()
    x.onCode = onCode
    x.unavailable = unavailable
    return x
  }
  func updateUIViewController(_ controller: ScannerController, context: Context) {}
  static func dismantleUIViewController(_ controller: ScannerController, coordinator: ()) {
    controller.stop()
  }
}
private final class ScannerController: UIViewController, AVCaptureMetadataOutputObjectsDelegate {
  var onCode: ((String) -> Void)?
  var unavailable: (() -> Void)?
  private let session = AVCaptureSession()
  private let worker = DispatchQueue(label: "org.portallab.camera")
  private var layer: AVCaptureVideoPreviewLayer?
  private var accepted = false
  override func viewDidLoad() {
    super.viewDidLoad()
    guard let camera = AVCaptureDevice.default(for: .video),
      let input = try? AVCaptureDeviceInput(device: camera), session.canAddInput(input)
    else {
      DispatchQueue.main.async { [weak self] in self?.unavailable?() }
      return
    }
    session.addInput(input)
    let output = AVCaptureMetadataOutput()
    guard session.canAddOutput(output) else {
      DispatchQueue.main.async { [weak self] in self?.unavailable?() }
      return
    }
    session.addOutput(output)
    output.setMetadataObjectsDelegate(self, queue: .main)
    output.metadataObjectTypes = [.qr]
    let preview = AVCaptureVideoPreviewLayer(session: session)
    preview.videoGravity = .resizeAspectFill
    view.layer.addSublayer(preview)
    layer = preview
    worker.async { [session] in session.startRunning() }
  }
  override func viewDidLayoutSubviews() {
    super.viewDidLayoutSubviews()
    layer?.frame = view.bounds
  }
  func stop() { worker.async { [session] in if session.isRunning { session.stopRunning() } } }
  func metadataOutput(
    _ output: AVCaptureMetadataOutput, didOutput metadataObjects: [AVMetadataObject],
    from connection: AVCaptureConnection
  ) {
    guard !accepted,
      let code = metadataObjects.compactMap({
        ($0 as? AVMetadataMachineReadableCodeObject)?.stringValue
      }).first(where: { $0.hasPrefix("PLDECK1|") })
    else { return }
    if Invitation(code) != nil {
      accepted = true
      stop()
    }
    onCode?(code)
  }
}
