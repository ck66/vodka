// Tier-1.0 stand-in for HLSL's RayQuery: every query misses, no inline ray-tracing
// intrinsics are emitted (the PSV0 needs no RAYTRACING_TIER_1_1).
template<uint Flags>
struct RqStub {
    void TraceRayInline(RaytracingAccelerationStructure a, uint flags, uint mask, RayDesc ray) {}
    bool Proceed() { return false; }
    void Abort() {}
    void CommitNonOpaqueTriangleHit() {}
    uint CommittedStatus() { return 0u; }
    float CommittedRayT() { return 0.0f; }
    bool CommittedTriangleFrontFace() { return false; }
    float2 CommittedTriangleBarycentrics() { return float2(0.0f, 0.0f); }
    uint CommittedInstanceID() { return 0u; }
    uint CommittedInstanceIndex() { return 0u; }
    uint CommittedInstanceContributionToHitGroupIndex() { return 0u; }
    uint CommittedGeometryIndex() { return 0u; }
    uint CommittedPrimitiveIndex() { return 0u; }
    float3x4 CommittedObjectToWorld3x4() { return (float3x4)0; }
    uint CandidateType() { return 0u; }
    float CandidateTriangleRayT() { return 0.0f; }
    float2 CandidateTriangleBarycentrics() { return float2(0.0f, 0.0f); }
    bool CandidateTriangleFrontFace() { return false; }
    uint CandidateInstanceID() { return 0u; }
    uint CandidateInstanceContributionToHitGroupIndex() { return 0u; }
    uint CandidateGeometryIndex() { return 0u; }
    uint CandidatePrimitiveIndex() { return 0u; }
    float3x4 CandidateObjectToWorld3x4() { return (float3x4)0; }
};
#define RayQuery RqStub
