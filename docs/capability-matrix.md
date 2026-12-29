# XRPC capability matrix

Client (C) and server (S) support by SDK. Each supported role has a
conformance test. `n/a` marks capabilities outside the SDK surface.

Test references are backtick spans of one form per language: `go/<directory>::<TestName>`
(`go::<TestName>` for the root package), `ctest::<name>` (a test of `cpp/CMakeLists.txt`),
`python/<file>::<Class>::<test>`, `rust/<file>::<function>`, and `node/<file>::<title>` or
`ts/<file>::<title>` (the title of the `test(...)` call). Run the suites with the commands
under "Running the tests" at the end.

## Matrix

| Profile / mode | Go | C++ | Rust | Python | Node | TS |
| --- | --- | --- | --- | --- | --- | --- |
| http.v1 Unix unary | C yes, S yes | C yes, S yes | C yes, S yes | C yes, S yes | C yes, S yes | n/a |
| http.v1 TLS unary | C yes, S yes | n/a | n/a | C yes, S yes | C yes, S yes | C yes, S n/a |
| http.v1 event stream | C yes, S yes | C n/a, S yes | n/a | n/a | n/a | C yes, S n/a |
| grpc.v1 Unix | C yes, S yes | C yes, S yes | n/a | n/a | n/a | n/a |
| grpc.v1 TLS unary/stream | C yes, S yes | n/a | n/a | n/a | n/a | n/a |
| grpc.v1 session option | C yes, S yes | n/a | n/a | n/a | n/a | n/a |
| udp.v1 unary | C yes, S yes | C yes, S yes | n/a | n/a | n/a | n/a |
| Method addressing | C yes, S n/a | C n/a, S yes | n/a | n/a | n/a | n/a |

## Cells

Each row describes one role, its interface and its tests.

### http.v1 Unix unary

| Language | Role | Status | Use / scope | Tests |
| --- | --- | --- | --- | --- |
| Go | C | yes | Unary HTTP clients over Unix sockets | `go/httpx::TestFiniteCallAndGenerationFence`, `go/httpx::TestMutationCancellationIsUnknownAndNotReplayed`, `go/httpx::TestClientRejectsOverloadBeforeDial`, `go/httpx::TestClientGeneratesARequestIdentityWhenNoneIsGiven`, `go/conformance::TestOneMethodNameReachesEveryProfile` |
| Go | S | yes | Local HTTP service endpoints | `go/httpx::TestCommonWireCorpus`, `go/httpx::TestRejectedBodyCannotBecomeNextRequest`, `go/httpx::TestHeadHasNoBodyBudget`, `go/httpx::TestDiscoveryRouteTakesAQueryWithoutAnInstance`, `go/conformance::TestHTTPForcedCloseRetainsLeaseUntilHandlerReturns`, `go/unix::TestOwnershipAndReplacement` |
| C++ | C | yes | Unix socket clients | `ctest::xrpc_cpp_runtime`, `ctest::xrpc_cpp_http_host`, `ctest::xrpc_cpp_fault` |
| C++ | S | yes | HTTP hosts with request limits | `ctest::xrpc_cpp_http_host`, `ctest::xrpc_cpp_wire`, `ctest::xrpc_cpp_json_http`, `ctest::xrpc_cpp_resources`, `ctest::xrpc_cpp_method_http` |
| Rust | C | yes | Native Unix clients and C ABI calls | `rust/tests/http.rs::persistent_connections_fencing_and_discovery`, `rust/tests/dispositions.rs::answers_and_faults_from_a_host_are_response_received`, `rust/tests/resources.rs::shared_wire_corpus_runs_through_native_parser` |
| Rust | S | yes | Local service host | `rust/tests/http.rs::missing_receipt_never_replays_mutation`, `rust/tests/http.rs::admission_and_trickle_are_bounded`, `rust/tests/http.rs::lease_refuses_competitors_and_preserves_replacement`, `rust/tests/http.rs::discovery_route_takes_a_query_without_an_instance` |
| Python | C | yes | Local control clients | `python/tests/test_http.py::HostTests::test_fencing_discovery_get_head_and_caller_id`, `python/tests/test_dispositions.py::DispositionTests::test_an_answer_is_response_received_and_faults_carry_status_code_and_disposition`, `python/tests/test_native_conformance.py::NativeConformanceTests::test_common_wire_corpus_through_native_parser_and_dispatch` |
| Python | S | yes | Unix control endpoints | `python/tests/test_http.py::HostTests::test_rejected_unread_body_never_becomes_second_request`, `python/tests/test_http.py::HostTests::test_connections_and_shared_blocking_slots_are_bounded`, `python/tests/test_http.py::HostTests::test_discovery_route_takes_a_query_without_an_instance`, `python/tests/test_unix.py::UnixTests::test_sigkill_stale_inode_explicit_reclaim_restart_and_old_instance_rejected` |
| Node | C | yes | Node clients | `node/test/rpc.test.cjs::one shared client reuses connections and rejects stale/remote references`, `node/test/rpc.test.cjs::every call outcome carries one of the three dispositions` |
| Node | S | yes | Application discovery endpoint | `node/test/unix.test.cjs::a Unix host serves fenced RPC calls on a 0600 socket and removes it on close`, `node/test/unix.test.cjs::a stale socket left by a killed process is reclaimed`, `node/test/unix.test.cjs::a socket with a live owner is never taken over` |
| TS | C, S | n/a | `fetch` cannot dial a Unix socket; the TypeScript client takes `http(s)` URLs, and browsers have no access to private sockets | none |

### http.v1 TLS unary

| Language | Role | Status | Use / scope | Tests |
| --- | --- | --- | --- | --- |
| Go | C | yes | HTTPS clients | `go/httpx::TestTLSHandshakeDoesNotOutliveCaller`, `go/httpx::TestTLSForServiceResolvedOnceAndCloned`, `go/conformance::TestBootstrapCredentialsDriveNativeMTLS`, `go/httpx::TestSubscribeEventsVerifiesServerCertificates` |
| Go | S | yes | TLS hosts using `httpx.ServeEdge` and `HostOptions.TLSConfig` | `go/httpx::TestEdgeServesTLSAndPopulatesRequestTLS`, `go/httpx::TestEdgeMutualTLSExposesThePeerCertificate`, `go/httpx::TestEdgeKeepsItsConnectionLimitBelowTLS`, `go/httpx::TestTLSConfigurationRules` |
| C++ | C, S | n/a | Unix endpoints only | none |
| Rust | C, S | n/a | Outside the SDK interface | none |
| Python | C | yes | HTTPS and WSS clients | `python/tests/test_https_client.py::HttpsClientTests::test_native_tls_close_yield_never_lends_a_closing_session`, `python/tests/test_websocket.py::WebSocketTests::test_real_wss_validates_certificate_and_hostname` |
| Python | S | yes | HTTP behind a TLS terminator. Direct `ssl_context=` listeners are rejected | `python/tests/test_app.py::AppTests::test_direct_tls_rejected_before_opening_listener`, `python/tests/test_app.py::AppTests::test_declared_oversized_body_is_native_413_before_domain_dispatch` |
| Node | C | yes | Desktop `HTTPClient` over HTTPS | `node/test/diagnostic-client.test.cjs::client TLS rejects verification overrides, connection factories and legacy protocols`, `node/test/diagnostic-client.test.cjs::trusted CA does not permit a mismatched HTTPS hostname` |
| Node | S | yes | `createBoundHTTPHost` with TLS and bearer authorization | `node/test/rpc.test.cjs::public startup loader reads actual bounded grants and authenticates native mutual TLS`, `node/test/rpc.test.cjs::authorization must return true before the live RPC deadline to dispatch`, `node/test/rpc.test.cjs::a discovery route takes a query without an instance and the handler sees it` |
| TS | C | yes | Web and Node clients use the platform `fetch` implementation | `ts/test/call.test.mjs::a JSON call carries the XRPC request headers and returns the parsed answer`, `ts/test/call.test.mjs::the standard error envelope becomes a response_received failure`, `ts/test/call.test.mjs::a changed or missing server instance fails with conflict and an unknown outcome` |
| TS | S | n/a | the TypeScript package is a client | none |

### http.v1 event stream

| Language | Role | Status | Use / scope | Tests |
| --- | --- | --- | --- | --- |
| Go | S | yes | `httpx.ServeEvents` | `go/httpx::TestServeEventsFramesAndResume`, `go/httpx::TestServeEventsResetsAnUnknownCursor`, `go/httpx::TestServeEventsHeartbeat`, `go/httpx::TestStreamOutlivesTwiceTheServerWriteTimeout`, `go/httpx::TestDrainSendsClosingAndShutdownDoesNotWaitForStreams` |
| Go | C | yes | `httpx.SubscribeEvents` | `go/httpx::TestSubscribeEventsResumesAcrossConnections`, `go/httpx::TestSubscribeEventsDeliversResetAndForgetsTheCursor`, `go/httpx::TestSubscribeEventsSurvivesAHostRestart`, `go/httpx::TestSubscribeEventsReconnectsAfterSilence`, `go/httpx::TestReconnectBackoffIsFullJitterFrom500msTo5s`, `go/httpx::TestSubscribeEventsOverATLSEdge` |
| C++ | C | n/a | Server-side event streaming only | none |
| C++ | S | yes | Read-only events on a Unix HTTP server | `ctest::xrpc_cpp_http_events`, `go/httpx::TestCPPEventStreamInterop`, `ts/test/events-cpp.test.mjs::C++ event source resets then resumes with the TypeScript client` |
| Rust | C, S | n/a | Outside the SDK interface | none |
| Python | C, S | n/a | `RawStreamResponse` carries plain streaming responses | none |
| Node | C, S | n/a | Node uses the TypeScript client for streams | none |
| TS | C | yes | Browser and Node `events()` | `ts/test/events.test.mjs::events arrive in order with their id, type and data`, `ts/test/events.test.mjs::a dropped connection resumes with Last-Event-ID and delivers each event once`, `ts/test/events.test.mjs::reset forgets the cursor, calls onReset and keeps the stream`, `ts/test/events.test.mjs::closing is announced to onClosing, then the client reconnects and resumes`, `ts/test/events.test.mjs::reconnect delays are full jitter between 0 and a cap that grows from 500 ms to 5 s`, `ts/test/events.test.mjs::a silent connection is abandoned after the idle timeout and heartbeats keep it alive`, `ts/test/sse.test.mjs::frames, comments, line endings and fields follow the SSE rules` |
| TS | S | n/a | the TypeScript package is a client | none |

### grpc.v1 Unix

| Language | Role | Status | Use / scope | Tests |
| --- | --- | --- | --- | --- |
| Go | C | yes | `grpcx.Profile` and `grpcx.Dial` | `go/grpcx::TestNativeGRPCDeadlineAndInstanceFence`, `go/grpcx::TestProfileSeparatesRepresentationAndWireBudgets`, `go/grpcx::TestKnownNotSentSurvivesProfileMapping`, `go/grpcx::TestProfileGeneratesARequestIdentityWhenNoneIsGiven` |
| Go | S | yes | `grpcx.ServeWithOptions` | `go/grpcx::TestSharedNativeGRPCWireCorpus`, `go/grpcx::TestTransportConnectionLimit`, `go/grpcx::TestLongUnaryEffectiveBudgetRetainsActualWork`, `go/grpcx::TestApplicationMarkerFailsClosed`, `go/conformance::TestGRPCForcedCloseRetainsLeaseUntilHandlerReturns` |
| C++ | C | yes | Native local gRPC clients | `ctest::xrpc_cpp_grpc` |
| C++ | S | yes | Native local gRPC servers | `ctest::xrpc_cpp_grpc` |
| Rust | C, S | n/a | HTTP over Unix only (`lacks:rust/Cargo.toml:tonic`) | none |
| Python | C, S | n/a | HTTP only (`absent:python/xgc2_xrpc/grpc.py`) | none |
| Node | C, S | n/a | Outside the SDK interface | none |
| TS | C, S | n/a | Browser transport uses HTTP | none |

### grpc.v1 TLS unary/stream

| Language | Role | Status | Use / scope | Tests |
| --- | --- | --- | --- | --- |
| Go | C | yes | `grpcx.Dial` with a TLS endpoint | `go/grpcx::TestSetupSocketBudgetIncludesTLSAndHTTP2Preface`, `go/conformance::TestNativeGRPCClientDoesNotOfferLegacyTLS` |
| Go | S | yes | TLS management service via `grpcx.ServeSession` | `go/grpcx::TestSessionTLSConfigurationRules`, `go/grpcx::TestSessionAuthenticatesThroughACallerSuppliedPin`, `go/grpcx::TestSessionMessageSizeLimits` |
| C++ | C, S | n/a | Outside the SDK interface | none |
| Rust | C, S | n/a | Outside the SDK interface | none |
| Python | C, S | n/a | HTTP only (`absent:python/xgc2_xrpc/grpc.py`) | none |
| Node | C, S | n/a | Outside the SDK interface | none |
| TS | C, S | n/a | Outside the SDK interface | none |

### grpc.v1 session option

| Language | Role | Status | Use / scope | Tests |
| --- | --- | --- | --- | --- |
| Go | C | yes | Long-lived connections via `grpcx.DialSession` | `go/grpcx::TestSessionStreamOutlivesTheCallBudget`, `go/grpcx::TestSessionAuthenticatesThroughACallerSuppliedPin`, `go/grpcx::TestSessionKeepaliveParametersAreNotOverridden`, `go/grpcx::TestSessionClientKeepalivePingsAreSent` |
| Go | S | yes | Long-lived connections via `grpcx.ServeSession` | `go/grpcx::TestSessionStreamAdmission`, `go/grpcx::TestSessionServerKeepalivePingsAreSent`, `go/grpcx::TestSessionServerKeepaliveClosesADeadPeer`, `go/grpcx::TestSessionShutdownGivesStreamsTheirBudgetThenCloses`, `go/grpcx::TestSessionProductInterceptorsRunInsideTheGateAndPrimariesAreReserved` |
| C++ | C, S | n/a | Go only | none |
| Rust | C, S | n/a | Outside the SDK interface | none |
| Python | C, S | n/a | Outside the SDK interface | none |
| Node | C, S | n/a | Outside the SDK interface | none |
| TS | C, S | n/a | Outside the SDK interface | none |

### udp.v1 unary

| Language | Role | Status | Use / scope | Tests |
| --- | --- | --- | --- | --- |
| Go | C | yes | Datagram calls using `udpx.Client` or `udpx.Profile` | `go/udpx::TestRoundTrip`, `go/udpx::TestRetransmissionExecutesAtMostOnce`, `go/udpx::TestWrongKeyAndUnknownKeyAreSilentAndOutcomeUnknown`, `go/udpx::TestPinnedInstanceAndServerRestart`, `go/udpx::TestRetransmissionSchedule`, `go/udpx::TestLossDuplicationAndReorderingExecuteEachRequestOnce`, `go/udpx::TestInterop`, `go/udpx::TestGoldenVectors` |
| Go | S | yes | Datagram servers using `udpx.Listen` | `go/udpx::TestHandlerMayReplyAfterItReturns`, `go/udpx::TestMissedDeadlineProducesNoReply`, `go/udpx::TestReplayIsServedFromTheCacheOnlyWithinTheWindow`, `go/udpx::TestPerSourceRateLimitDropsTheExcess`, `go/udpx::TestDrainingServerRefusesNewRequestsButServesTheCache`, `go/udpx::TestMalformedAndUnauthenticatedDatagramsAreDroppedSilently`, `go/udpx::FuzzDispatch` |
| C++ | C | yes | `udp::Client` | `ctest::xrpc_cpp_udp_server`, `ctest::xrpc_cpp_udp_interop` |
| C++ | S | yes | `udp::Server` | `ctest::xrpc_cpp_udp_wire`, `ctest::xrpc_cpp_udp_server`, `ctest::xrpc_cpp_udp_server_ipv6`, `ctest::xrpc_cpp_udp_interop` |
| Rust | C, S | n/a | Outside the SDK interface | none |
| Python | C, S | n/a | Outside the SDK interface | none |
| Node | C, S | n/a | Outside the SDK interface | none |
| TS | C, S | n/a | No raw datagrams in the browser | none |

### Method addressing

| Language | Role | Status | Use / scope | Tests |
| --- | --- | --- | --- | --- |
| Go | C | yes | `Dispatcher.CallMethod` across HTTP, gRPC and UDP | `go::TestParseMethod`, `go::TestMethodCallMapsEveryProfile`, `go::TestCallMethodDispatchesByProfile`, `go::TestCallMethodFailsBeforeSending`, `go/conformance::TestOneMethodNameReachesEveryProfile`, `go/conformance::TestAnsweredErrorsKeepTheirCodeAndDisposition`, `go/conformance::TestMethodInteropServesTheSameNamesOverBothProfiles`, `go/conformance::TestMethodInteropErrorsKeepTheirCodes`, `go/udpx::TestDispatcherComposesUDPForMethodCalls`, `go::TestDescribeListsCapabilitiesPerEntity` |
| Go | S | n/a | Go hosts register individual HTTP and datagram handlers | none |
| C++ | C | n/a | C++ uses the transport client directly | none |
| C++ | S | yes | `MethodRouter` serves HTTP and UDP | `ctest::xrpc_cpp_method`, `ctest::xrpc_cpp_method_udp`, `ctest::xrpc_cpp_method_http`, `ctest::xrpc_cpp_method_interop`, `go/conformance::TestMethodInteropDescribeListsTheCapabilityPerEntity` |
| Rust | C, S | n/a | Outside the SDK interface | none |
| Python | C, S | n/a | Outside the SDK interface | none |
| Node | C, S | n/a | Outside the SDK interface | none |
| TS | C, S | n/a | Browser clients call HTTP endpoints directly | none |

## Common mechanics

The mechanics of [contracts/runtime.md](../contracts/runtime.md) are implemented in every
language that has the matching cell. These tests show the three that are easiest to get
subtly different.

| Mechanic | Language | Tests |
| --- | --- | --- |
| Three dispositions (`not_sent`, `outcome_unknown`, `response_received`) | Go | `go/httpx::TestMutationCancellationIsUnknownAndNotReplayed`, `go/udpx::TestWrongKeyAndUnknownKeyAreSilentAndOutcomeUnknown` |
| | C++ | `ctest::xrpc_cpp_http_host`, `ctest::xrpc_cpp_udp_server` |
| | Rust | `rust/tests/dispositions.rs::nothing_sent_is_not_sent`, `rust/tests/dispositions.rs::a_request_that_outlives_its_budget_is_outcome_unknown` |
| | Python | `python/tests/test_dispositions.py::DispositionTests::test_nothing_sent_and_a_lost_reply` |
| | Node | `node/test/rpc.test.cjs::every call outcome carries one of the three dispositions` |
| | TS | `ts/test/call.test.mjs::the deadline covers the whole call and leaves an unknown outcome` |
| A pinned call answered by another instance fails with `conflict` and `outcome_unknown` | Go | `go/udpx::TestPinnedRetransmissionIsRefusedByARestartedServer` |
| | C++ | `ctest::xrpc_cpp_fault`, `ctest::xrpc_cpp_udp_server` |
| | TS | `ts/test/call.test.mjs::a changed or missing server instance fails with conflict and an unknown outcome` |
| Instance identities are 128 random bits as hexadecimal | Python | `python/tests/test_dispositions.py::DispositionTests::test_instance_ids_are_128_random_bits_as_hex` |
| | Node | `node/test/unix.test.cjs::instance identities are 128 random bits as hex` |
| Request identity generated when the caller gives none | Go | `go/httpx::TestClientGeneratesARequestIdentityWhenNoneIsGiven`, `go::TestDispatcherGivesACallWithoutAnIdentityAFreshOne` |
| | TS | `ts/test/call.test.mjs::request IDs are generated in the shared grammar and an empty GET has no body` |
| Limits are plain configuration with the documented defaults | Python | `python/tests/test_app.py::AppTests::test_plain_limits_and_runtime_defaults_are_the_documented_table` |
| | Rust | `rust/tests/resources.rs::plain_limits_are_applied_to_limits_and_native_pool_bounds` |
| | Node | `node/test/rpc.test.cjs::defaults: 30 s call budget, 5 s header timeout, 1 MiB responses for RPC hosts` |

## Running the tests

```sh
(cd go && go vet ./... && go test ./... && CGO_ENABLED=1 go test -race ./...)
(mkdir -p build && cd build && cmake .. && cmake --build . -- -j2 && ctest --output-on-failure)   # add -DXGC2_XRPC_COMPONENTS="...;grpc" for gRPC
(cd rust && cargo test --locked)
PYTHONPATH=python python3 -m unittest discover -s python/tests
(cd node && npm ci && npm test)
(cd ts && npm ci && npm test)
python3 tools/check-matrix.py
```

The cross-language tests need the C++ interop servers; `.xgc2/scripts/ci-interop.sh` builds
them and runs the Go tests against them (see
[contracts/fault-conformance.md](../contracts/fault-conformance.md)). The CI workflow
`.github/workflows/ci.yml` runs every command above.
