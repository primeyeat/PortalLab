import Combine
import CryptoKit
// SPDX-License-Identifier: GPL-3.0-or-later
import Foundation
import Network
import Security

struct DeckFigure: Identifiable, Decodable, Equatable {
  let id: Int
  let name: String
  let kind: String
  let game: Int
  var group: String {
    switch kind {
    case "Top", "Bottom": return "Halves"
    case "Trap": return "Traps"
    case "Item": return "Items"
    case "Vehicle": return "Vehicles"
    case "Crystal": return "Crystals"
    default: return "Figures"
    }
  }
  func target(_ player: Int) -> Int {
    switch kind {
    case "Bottom": return player + 2
    case "Trap": return 4
    case "Item": return 5
    case "Vehicle": return 6
    default: return player
    }
  }
}
struct SavedFigure: Decodable, Equatable, Identifiable {
  let id: Int
  let when: Int64
  let versions: Int
  let boss: String
  let confirm: Bool
  let error: Bool
  var date: Date { Date(timeIntervalSince1970: TimeInterval(when)) }
}
struct DeckState: Decodable, Equatable {
  let rev: Int
  let slots: [Int]
  let phases: [String]
  let ready: Bool
  let preview: Bool
  let saving: Bool
  let busy: Bool
  let gate: String
  let writes: Int
  let status: String
  let profile: String
  let updates: [Int]
  let checked: [Bool]
  let progress: [SavedFigure]
  let favorites: [Int]?
  let can_label: Bool?
  static let offline = DeckState(
    rev: 0, slots: Array(repeating: -1, count: 7), phases: Array(repeating: "", count: 7),
    ready: false, preview: false, saving: false, busy: false, gate: "Connect your Deck.", writes: 0,
    status: "Offline", profile: "", updates: Array(repeating: 0, count: 7),
    checked: Array(repeating: false, count: 7), progress: [], favorites: [], can_label: false)
}
private struct Envelope: Decodable {
  let t: String
  let v: Int?
  let state: DeckState
  let items: [DeckFigure]?
  let ok: Bool?
  let message: String?
}
struct Invitation {
  let ip: String
  let port: UInt16
  let pin: String
  let token: String
  init?(_ text: String) {
    let v = text.trimmingCharacters(in: .whitespacesAndNewlines).components(separatedBy: "|")
    guard v.count == 5, v[0] == "PLDECK1", let port = UInt16(v[2]), port >= 1024,
      v[3].range(of: "^[0-9a-f]{64}$", options: .regularExpression) != nil,
      v[4].range(of: "^[A-Za-z0-9_-]{32}$", options: .regularExpression) != nil
    else { return nil }
    let bytes = v[1].split(separator: ".", omittingEmptySubsequences: false).compactMap {
      UInt8($0)
    }
    guard bytes.count == 4, bytes.map({ String($0) }).joined(separator: ".") == v[1] else {
      return nil
    }
    let local =
      bytes[0] == 10 || (bytes[0] == 172 && (16...31).contains(bytes[1]))
      || (bytes[0] == 192 && bytes[1] == 168)
    guard local else { return nil }
    self.ip = v[1]
    self.port = port
    pin = v[3]
    token = v[4]
  }
}

@MainActor final class DeckLink: ObservableObject {
  enum Phase { case idle, connecting, online, offline }
  @Published private(set) var phase: Phase = .idle
  @Published private(set) var entries: [DeckFigure] = []
  @Published private(set) var state = DeckState.offline
  @Published private(set) var pending = false
  @Published var note: String?
  @Published var failure: String?
  private var code: Invitation?
  private var phone = ""
  private var connection: NWConnection?
  private var bytes = Data()
  private var monitor: Task<Void, Never>?
  private var reconnect: Task<Void, Never>?
  private var generation = 0
  private var retries = 0
  private var waiting = false
  private var backgrounded = false
  private var lastPacket = Date()
  private var lastAction = Date.distantPast
  private var hadSession = false
  var hasPair: Bool { code != nil }
  var address: String { code?.ip ?? "" }
  var canChange: Bool {
    phase == .online && !pending && state.ready && !state.saving && !state.busy
      && state.gate.isEmpty
  }
  func figure(_ index: Int) -> DeckFigure? {
    guard state.slots.indices.contains(index), entries.indices.contains(state.slots[index]) else {
      return nil
    }
    return entries[state.slots[index]]
  }
  private var saves = [Int: SavedFigure]()
  func saved(_ id: Int) -> SavedFigure? { saves[id] }
  var canLabel: Bool { phase == .online && !pending && (state.can_label ?? canChange) }
  func isStarred(_ item: DeckFigure) -> Bool { state.favorites?.contains(item.id) == true }
  func star(_ item: DeckFigure) {
    guard phase == .online, !pending else { return }
    pending = true
    lastAction = Date()
    note = nil
    send(["op": "favorite", "id": item.id, "value": isStarred(item) ? 0 : 1, "rev": state.rev])
  }
  func pair(_ data: String) {
    guard let value = Invitation(data) else {
      failure = "Scan the code shown in Phone on your Steam Deck."
      return
    }
    stopConnection()
    code = value
    phone = (UUID().uuidString + UUID().uuidString).replacingOccurrences(of: "-", with: "")
      .lowercased()
    hadSession = false
    retries = 0
    entries = []
    saves = [:]
    state = .offline
    note = nil
    start()
  }
  func start() {
    guard let invite = code, !backgrounded, let port = NWEndpoint.Port(rawValue: invite.port) else {
      return
    }
    stopConnection()
    phase = .connecting
    failure = nil
    let now = generation
    let tls = NWProtocolTLS.Options()
    let pin = invite.pin
    sec_protocol_options_set_min_tls_protocol_version(tls.securityProtocolOptions, .TLSv12)
    sec_protocol_options_set_verify_block(
      tls.securityProtocolOptions,
      { _, trust, finish in
        let raw = sec_trust_copy_ref(trust).takeRetainedValue()
        guard let chain = SecTrustCopyCertificateChain(raw) as? [SecCertificate],
          let leaf = chain.first
        else {
          finish(false)
          return
        }
        let der = SecCertificateCopyData(leaf) as Data
        let digest = SHA256.hash(data: der).map { String(format: "%02x", $0) }.joined()
        finish(digest == pin)
      }, DispatchQueue.global(qos: .userInitiated))
    let tcp = NWProtocolTCP.Options()
    tcp.noDelay = true
    let params = NWParameters(tls: tls, tcp: tcp)
    #if !targetEnvironment(simulator)
      params.requiredInterfaceType = .wifi
    #endif
    let c = NWConnection(host: NWEndpoint.Host(invite.ip), port: port, using: params)
    connection = c
    lastPacket = Date()
    c.stateUpdateHandler = { [weak self] value in
      DispatchQueue.main.async {
        guard let self, self.generation == now else { return }
        switch value {
        case .ready:
          self.send(["op": "join", "token": invite.token, "phone": self.phone])
          self.receive(now)
        case .failed, .cancelled: self.lost()
        default: break
        }
      }
    }
    c.start(queue: .main)
    monitor = Task { [weak self] in
      while !Task.isCancelled {
        try? await Task.sleep(nanoseconds: 500_000_000)
        guard let self, !Task.isCancelled, self.generation == now else { return }
        if Date().timeIntervalSince(self.lastPacket) > 8
          || (self.pending && Date().timeIntervalSince(self.lastAction) > 5)
        {
          self.lost()
          return
        }
        if self.phase == .online && !self.waiting && !self.pending {
          self.waiting = true
          self.send(["op": "poll"])
        }
      }
    }
  }
  func refresh() {
    retries = 0
    start()
  }
  private func receive(_ now: Int) {
    connection?.receive(minimumIncompleteLength: 1, maximumLength: 65536) {
      [weak self] data, _, end, error in
      DispatchQueue.main.async {
        guard let self, self.generation == now else { return }
        if let data, !data.isEmpty {
          self.bytes.append(data)
          guard self.bytes.count <= 2_000_000 else {
            self.lost()
            return
          }
          while let idx = self.bytes.firstIndex(of: 10) {
            let line = Data(self.bytes[..<idx])
            self.bytes.removeSubrange(...idx)
            guard self.accept(line) else {
              self.lost()
              return
            }
          }
        }
        if end || error != nil { self.lost() } else { self.receive(now) }
      }
    }
  }
  private func accept(_ line: Data) -> Bool {
    guard let m = try? JSONDecoder().decode(Envelope.self, from: line),
      m.state.slots.count == 7, m.state.phases.count == 7, m.state.rev >= 0,
      m.state.updates.count == 7, m.state.checked.count == 7,
      m.state.progress.count <= 5000, m.state.profile.utf8.count <= 48,
      m.state.updates.allSatisfy({ $0 >= 0 })
    else { return false }
    if m.t == "hello" {
      guard phase == .connecting, m.v == 1, let items = m.items, items.count <= 5000,
        items.enumerated().allSatisfy({
          $0.offset == $0.element.id && (0...6).contains($0.element.game)
            && $0.element.name.utf8.count <= 1024
        })
      else { return false }
      entries = items
      hadSession = true
      phase = .online
      failure = nil
      retries = 0
    } else if phase != .online {
      return false
    } else if m.t == "reply" {
      pending = false
      if m.ok != true { note = m.message ?? "Check the Deck and try again." }
    } else if m.t == "state" {
      waiting = false
    } else {
      return false
    }
    if let stars = m.state.favorites {
      guard stars.count <= entries.count, stars.allSatisfy({ entries.indices.contains($0) }) else {
        return false
      }
    }
    guard m.state.slots.allSatisfy({ $0 == -1 || entries.indices.contains($0) }) else {
      return false
    }
    lastPacket = Date()
    if state != m.state {
      var next = [Int: SavedFigure]()
      for value in m.state.progress {
        guard entries.indices.contains(value.id), next[value.id] == nil,
          value.boss.utf8.count <= 80, value.versions >= 0
        else { return false }
        next[value.id] = value
      }
      saves = next
      state = m.state
    }
    return true
  }
  private func send(_ value: [String: Any]) {
    guard var data = try? JSONSerialization.data(withJSONObject: value), let c = connection else {
      return
    }
    let now = generation
    data.append(10)
    c.send(
      content: data,
      completion: .contentProcessed { [weak self] err in
        if err != nil {
          DispatchQueue.main.async { if let self, self.generation == now { self.lost() } }
        }
      })
  }
  private func perform(_ body: [String: Any], rev: Int) {
    guard body["op"] as? String == "label" ? canLabel : canChange else {
      note = state.gate.isEmpty ? "Wait for the Deck to finish." : state.gate
      return
    }
    guard rev == state.rev else {
      note = "The slots changed. Check the portal and try again."
      return
    }
    pending = true
    lastAction = Date()
    note = nil
    send(body.merging(["rev": rev]) { a, _ in a })
  }
  func place(_ id: Int, player: Int, rev: Int) {
    perform(["op": "place", "id": id, "player": player], rev: rev)
  }
  func remove(_ slot: Int, rev: Int) { perform(["op": "remove", "slot": slot], rev: rev) }
  func label(_ id: Int, boss: String, rev: Int) {
    perform(["op": "label", "id": id, "boss": boss], rev: rev)
  }
  func keep(_ id: Int, rev: Int) { perform(["op": "keep", "id": id], rev: rev) }
  private func stopConnection() {
    generation += 1
    monitor?.cancel()
    monitor = nil
    reconnect?.cancel()
    reconnect = nil
    let c = connection
    connection = nil
    c?.stateUpdateHandler = nil
    c?.cancel()
    pending = false
    waiting = false
    bytes = Data()
  }
  private func lost() {
    let wasPending = pending
    stopConnection()
    if wasPending { note = "The connection changed. Check the Deck before trying again." }
    phase = .offline
    failure =
      hadSession
      ? "The Deck is still in control. Check Wi-Fi, then reconnect."
      : "Check Local Network permission, home Wi-Fi and the code on the Deck."
    guard hadSession, !backgrounded, retries < 2 else { return }
    retries += 1
    reconnect = Task { [weak self] in
      try? await Task.sleep(nanoseconds: 1_300_000_000)
      if !Task.isCancelled { self?.start() }
    }
  }
  func rest() {
    backgrounded = true
    if code != nil {
      stopConnection()
      phase = .offline
    }
  }
  func wake() {
    backgrounded = false
    if code != nil && phase == .offline { refresh() }
  }
  func forget() {
    let old = connection
    if let old, phase == .online {
      connection = nil
      old.stateUpdateHandler = nil
      old.send(
        content: Data("{\"op\":\"bye\"}\n".utf8),
        completion: .contentProcessed { _ in old.cancel() })
      DispatchQueue.main.asyncAfter(deadline: .now() + 1) { old.cancel() }
    }
    stopConnection()
    code = nil
    phone = ""
    entries = []
    saves = [:]
    state = .offline
    phase = .idle
    failure = nil
    note = nil
    hadSession = false
    retries = 0
  }
}
