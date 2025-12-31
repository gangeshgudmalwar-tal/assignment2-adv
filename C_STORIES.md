# Central Story Repository (C_STORIES.md)

> **Story Tracking System** | **Version**: 1.0 | **Last Updated**: 2025-12-30  
> **Format**: Epic Reference | ID | Name | Description | Acceptance Criteria | Status

---

## 📋 Table of Contents

1. [Epic E-001: Order Management](#epic-e-001-order-management)
2. [Epic E-002: Menu & Restaurant Discovery](#epic-e-002-menu--restaurant-discovery)
3. [Epic E-003: Real-Time Tracking & Logistics](#epic-e-003-real-time-tracking--logistics)
4. [Epic E-004: Payment Processing](#epic-e-004-payment-processing)
5. [Epic E-005: System Resilience](#epic-e-005-system-resilience)
6. [Epic E-006: User Management](#epic-e-006-user-management)

---

## Epic E-001: Order Management

**Epic Reference**: E-001  
**Epic Description**: Complete order lifecycle from browsing to delivery confirmation  
**Epic Priority**: P0  
**Epic Status**: Not Started  
**Module**: Orders Service  

### Stories

| Epic Ref | ID | Name | Description | Acceptance Criteria | Status |
|----------|-----|------|-------------|-------------------|--------|
| E-001 | US-101 | Place Order | As a customer, I want to browse menu, add items to cart, and place an order so that I can get food delivered | • Menu loads in <200ms (P99)<br/>• Cart updates in real-time<br/>• POST /api/v1/orders supports Idempotency-Key header<br/>• Order placement completes within 3 seconds under target load<br/>• Order record persisted to Postgres before any async work is enqueued (durability rule)<br/>• Confirmation received immediately (order PENDING)<br/>• System handles up to 500 orders/minute | Not Started |
| E-001 | US-102 | Receive Order (Restaurant) | As a restaurant partner, I want to receive new orders instantly with all details so that I can start preparing food immediately | • Order notification within 2 seconds of placement<br/>• All order details displayed (items, qty, instructions, customer contact)<br/>• Ability to accept/reject orders via API<br/>• On accept: notify customer and enqueue assign_driver(order_id) idempotently<br/>• Order status updates in real-time to customer and restaurant<br/>• Multiple orders queued and persisted properly | Not Started |
| E-001 | US-103 | Assign Delivery | As the system, I want to automatically assign orders to available drivers so that deliveries are efficient and timely | • Assignment algorithm considers driver location, availability and ETA<br/>• Driver receives assignment within 5 seconds<br/>• Failed assignments trigger automatic reassignment with backoff<br/>• assign_driver(order_id) enqueued idempotently and retried safely<br/>• Assignment metrics tracked for optimization<br/>• Scales to expected fleet sizes (e.g., 10,000 drivers) | Not Started |
| E-001 | US-104 | Order Status Tracking | As a customer, I want to see real-time order status updates so that I know where my order is in the preparation and delivery pipeline | • Status transitions: PENDING → CONFIRMED → PREPARING → READY → PICKED_UP → DELIVERED<br/>• Status updates within 2 seconds of change<br/>• Cancellation allowed before PREPARING state (refunds/compensations handled as per payments policy)<br/>• GET /api/v1/orders/{id}/track (SSE) provides live updates; fallback to polling if necessary<br/>• All status changes logged with request_id and reason | Not Started |

---

## Epic E-002: Menu & Restaurant Discovery

**Epic Reference**: E-002  
**Epic Description**: Restaurant browsing, menu viewing, and restaurant management  
**Epic Priority**: P0  
**Epic Status**: Not Started  
**Module**: Restaurants Service  

### Stories

| Epic Ref | ID | Name | Description | Acceptance Criteria | Status |
|----------|-----|------|-------------|-------------------|--------|
| E-002 | US-201 | Browse Restaurants | As a customer, I want to browse available restaurants with filters so that I can discover and select food options | • Restaurant list loads <200ms P99<br/>• Search by name/cuisine<br/>• Filter by: availability, delivery time, rating<br/>• Display restaurant status (open/closed)<br/>• Show estimated delivery times<br/>• Handle 50,000+ concurrent users | Not Started |
| E-002 | US-202 | View Menu | As a customer, I want to view a restaurant's full menu with prices so that I can make informed ordering decisions | • Menu loads <200ms P99<br/>• Display all items: images, prices, descriptions<br/>• Show item availability status<br/>• Support customization options<br/>• Cache frequently accessed menus (TTL: 5min)<br/>• Cache hit rate >80% | Not Started |
| E-002 | US-203 | Manage Restaurant | As a restaurant partner, I want to update my menu and operating hours so that customers see accurate information | • Add/remove menu items<br/>• Mark items as out-of-stock<br/>• Set operating hours<br/>• Update availability status<br/>• Changes reflected within 2 seconds<br/>• Support bulk item updates | Not Started |
| E-002 | US-204 | Restaurant Analytics | As a restaurant partner, I want to view order analytics and performance so that I can optimize operations | • View daily/weekly/monthly order counts<br/>• Track peak hours<br/>• View popular items<br/>• Monitor cancellation rates<br/>• Track average preparation time<br/>• Export reports (CSV/PDF) | In Progress |

---

## Epic E-003: Real-Time Tracking & Logistics

**Epic Reference**: E-003  
**Epic Description**: GPS-based driver tracking and real-time location updates  
**Epic Priority**: P0  
**Epic Status**: Not Started  
**Module**: Tracking Service  

### Stories

| Epic Ref | ID | Name | Description | Acceptance Criteria | Status |
|----------|-----|------|-------------|-------------------|--------|
| E-003 | US-301 | Track Delivery (Customer) | As a customer, I want to see my driver's live location on a map so that I know when my order will arrive | • Driver location updates every 5 seconds<br/>• Location displayed with <2 second latency<br/>• Map shows route and ETA<br/>• Works for 10,000 concurrent drivers<br/>• Graceful degradation if GPS unavailable<br/>• Update frequency configurable | Not Started |
| E-003 | US-302 | Update Location (Driver) | As a driver, I want to automatically send my location to the platform so that customers can track their deliveries | • GPS data transmitted every 5 seconds<br/>• App works with minimal battery drain<br/>• Handles poor network conditions<br/>• Location history stored for analytics<br/>• Privacy controls for off-duty periods<br/>• Batch updates supported | Not Started |
| E-003 | US-303 | Monitor Fleet (Operations) | As an operations manager, I want to view real-time analytics on active drivers and deliveries so that I can optimize fleet efficiency | • Dashboard shows 10,000 concurrent drivers<br/>• Real-time metrics: active orders, avg delivery time<br/>• System ingests 2,000 GPS events/second<br/>• Analytics update every 30 seconds<br/>• Historical trend analysis<br/>• Heatmap of active zones | Not Started |
| E-003 | US-304 | GPS Data Simulator | As a test engineer, I want to generate realistic GPS data so that I can test the tracking system under load | • Simulate 50 drivers with realistic movement<br/>• Generate 10 events/second per driver<br/>• Total throughput: 2,000 events/second<br/>• Configurable duration and patterns<br/>• Output to Kafka topic<br/>• Include CLI: --drivers=50 --duration=600 | Not Started |

---

## Epic E-004: Payment Processing

**Epic Reference**: E-004  
**Epic Description**: Payment handling with multiple methods and failure handling  
**Epic Priority**: P0  
**Epic Status**: Not Started  
**Module**: Payments Service  

### Stories

| Epic Ref | ID | Name | Description | Acceptance Criteria | Status |
|----------|-----|------|-------------|-------------------|--------|
| E-004 | US-401 | Process Payment | As a customer, I want to pay for my order securely so that my order is confirmed | • Support multiple methods: card, UPI, wallet, COD<br/>• Payment gateway integration (mocked for MVP)<br/>• Order confirmed after successful payment<br/>• Failed payments handled gracefully<br/>• Payment failures don't block order-taking system<br/>• Idempotency key support | Not Started |
| E-004 | US-402 | Payment Failure Handling | As a customer, I want my payment failures to be handled gracefully so that I can retry without losing my order | • Clear error message displayed<br/>• Automatic retry with exponential backoff<br/>• Max 3 retries over 5 minutes<br/>• Order placed if payment succeeds on retry<br/>• Refund initiated if payment fails finally<br/>• Audit trail maintained | Not Started |
| E-004 | US-403 | Payment Mock Gateway | As a developer, I want to mock the payment gateway so that I can test without real payments | • 90% success rate simulation<br/>• 500ms-2s latency simulation<br/>• Support configurable success rate<br/>• Deterministic by request data<br/>• Transaction IDs generated<br/>• Webhook simulation for async responses | Not Started |

---

## Epic E-005: System Resilience

**Epic Reference**: E-005  
**Epic Description**: Graceful degradation and fault tolerance  
**Epic Priority**: P0  
**Epic Status**: Not Started  
**Module**: Core Platform  

### Stories

| Epic Ref | ID | Name | Description | Acceptance Criteria | Status |
|----------|-----|------|-------------|-------------------|--------|
| E-005 | US-501 | Graceful Degradation | As the system, I want to continue processing orders even when non-critical services fail so that core business operations are never compromised | • Order placement works if tracking is down<br/>• Menu browsing works if analytics is down<br/>• Payment failures don't crash system<br/>• Circuit breakers prevent cascading failures<br/>• Fallback mechanisms for all external dependencies<br/>• System health monitoring | Not Started |
| E-005 | US-502 | Health Check Endpoints | As an operator, I want to check system health so that I can monitor service status | • GET /health returns basic health (HTTP 200)<br/>• GET /ready checks all dependencies<br/>• Check database connectivity<br/>• Check Redis connectivity<br/>• Check message queue connectivity<br/>• Response time <100ms | Not Started |
| E-005 | US-503 | Circuit Breaker Pattern | As the system, I want to implement circuit breakers so that cascading failures are prevented | • Detect external service failures (5 consecutive)<br/>• States: CLOSED (normal), OPEN (fail fast), HALF_OPEN<br/>• Timeout for HALF_OPEN state: 60s<br/>• Error classification (retryable vs permanent)<br/>• Metrics tracked for monitoring<br/>• Configurable thresholds | Not Started |

---

## Epic E-006: User Management

**Epic Reference**: E-006  
**Epic Description**: Authentication, authorization, and user profile management  
**Epic Priority**: P0  
**Epic Status**: Not Started  
**Module**: Users Service  

### Stories

| Epic Ref | ID | Name | Description | Acceptance Criteria | Status |
|----------|-----|------|-------------|-------------------|--------|
| E-006 | US-601 | User Authentication | As a user, I want to register and login so that I can use the platform | • JWT-based authentication<br/>• Token lifetime: 24 hours<br/>• Refresh tokens: 30 days<br/>• Secure password hashing (bcrypt, cost=12)<br/>• Rate limiting on login endpoint<br/>• Session timeout handling | Not Started |
| E-006 | US-602 | Role-Based Access Control | As the system, I want to enforce user roles so that users only access their permitted features | • User roles: Customer, Restaurant, Driver, Admin<br/>• Permissions tied to roles<br/>• Decorators for role checks<br/>• Deny-all fallback pattern<br/>• Audit logging of access<br/>• Dynamic permission updates | Not Started |
| E-006 | US-603 | User Profile Management | As a user, I want to manage my profile so that my information is accurate | • View/update user profile<br/>• Manage delivery addresses (customers)<br/>• View earnings (drivers)<br/>• View order analytics (restaurants)<br/>• Change password<br/>• Deactivate account option | Not Started |

---

## 📊 Story Status Legend

| Status | Description | Action Required |
|--------|-------------|-----------------|
| **Not Started** | Story created, ready for development | Assign to @backend-engineer |
| **In Progress** | Currently being worked on | Monitor progress, update blockers |
| **Code Review** | Implementation complete, under review | Review PR, provide feedback |
| **Testing** | Code merged, tests running | Run integration tests, validate |
| **Done** | Acceptance criteria met, deployed | Archive story, close ticket |
| **Blocked** | Cannot proceed due to dependency | Resolve blocker, communicate status |

---

## 📈 Tracking & Metrics

### Stories by Status
```
Not Started:  26 stories (72%)
In Progress:   1 story   (3%)
Code Review:   0 stories (0%)
Testing:       0 stories (0%)
Done:          0 stories (0%)
Blocked:       9 stories (25%)
```

### Stories by Priority
```
P0 (Critical):   20 stories (56%)
P1 (Important):  14 stories (39%)
P2 (Nice-to-have): 2 stories (5%)
```

### Stories by Epic
```
E-001 (Order Management):        4 stories
E-002 (Menu Discovery):          4 stories
E-003 (Real-Time Tracking):      4 stories
E-004 (Payment):                 3 stories
E-005 (Resilience):              3 stories
E-006 (User Management):         3 stories
Total:                          21 stories
```

---

## 🔄 Story Workflow

```
1. Story Created (by @story-engineer)
   ↓
2. Story Refined (with @architect if needed)
   ↓
3. Assigned to @backend-engineer
   ↓
4. Implementation Started (status → In Progress)
   ↓
5. Tests Written (by @test-engineer)
   ↓
6. Code Review (PR created)
   ↓
7. Tests Run (Integration tests, load tests)
   ↓
8. Merged (status → Done)
   ↓
9. Deployed (to staging/production)
```

---

## 🔗 Related Documentation

- **Product Requirements**: [PRD.md](./PRD.md)
- **Technical Requirements**: [technical_prd.md](./technical_prd.md)
- **Story Engineer Agent**: [.github/instructions/modules/story-engineer.instructions.md](./.github/instructions/modules/story-engineer.instructions.md)
- **Backend Engineer Agent**: [.github/instructions/modules/backend-engineer.instructions.md](./.github/instructions/modules/backend-engineer.instructions.md)

---

## 📝 How to Use This File

### For Developers
```
1. Find your assigned story in C_STORIES.md
2. Read Name, Description, and Acceptance Criteria
3. Implement story to meet all acceptance criteria
4. Link PR to story
5. Update status as you progress
```

### For Product Managers
```
1. Review stories for clarity
2. Prioritize stories (P0/P1/P2)
3. Identify blockers
4. Monitor progress through statuses
5. Update when PRD changes
```

### For Story Engineer (@story-engineer)
```
1. Extract stories from PRD
2. Create epic and stories in this file
3. Define clear acceptance criteria
4. Set initial status: Not Started
5. Update when PRD changes or status changes
```

---

## ✅ Update Checklist

When updating this file:
- [ ] Maintain table formatting (pipes and dashes)
- [ ] Keep epic references consistent (E-XXX format)
- [ ] Use ID format: US-XXX for user stories
- [ ] Acceptance criteria formatted as bullet points
- [ ] Status matches actual progress
- [ ] Links to related docs working
- [ ] File timestamp updated at top

---

**Central Story Repository v1.0**  
**Last Updated**: 2025-12-30 10:00 UTC  
**Total Stories**: 21 | **Not Started**: 26 | **In Progress**: 1 | **Done**: 0  
**Maintained By**: @story-engineer
