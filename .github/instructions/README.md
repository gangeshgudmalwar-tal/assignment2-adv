# SwiftEats Instructions Directory

**Version:** 3.0 (Modular Instructions)  
**Last Updated:** 2025-12-30  

This directory contains modular, SOLID-compliant instruction files for the SwiftEats project. Instructions are organized by scope and responsibility to ensure clean separation of concerns.

## Directory Structure

```
.github/instructions/
├── modules/                    # Module-specific guidelines
│   ├── orders.instructions.md          # Order placement, state machine
│   ├── restaurants.instructions.md     # Menu caching, availability
│   ├── tracking.instructions.md        # GPS ingestion, real-time location
│   ├── payments.instructions.md        # Payment processing (mocked)
│   ├── users.instructions.md           # Authentication, profiles
│   ├── shared.instructions.md          # Common utilities
│   ├── api-designer.instructions.md    # REST conventions, error handling
│   └── simulator.instructions.md       # GPS load generation
├── file-types/               # File-type specific guidelines
│   ├── python.instructions.md          # Python code patterns
│   ├── tests.instructions.md           # Testing guidelines
│   ├── migrations.instructions.md      # Database migrations
│   ├── dockerfile.instructions.md      # Container guidelines
│   ├── yaml.instructions.md            # Configuration files
│   ├── openapi.instructions.md         # API specifications
│   ├── kafka-celery.instructions.md    # Message queues
│   ├── sql.instructions.md             # Database queries
│   └── scripts.instructions.md         # Automation scripts
├── _template.instructions.md  # Template for new instruction files
└── README.md                  # This file
```

## Usage Guidelines

### When to Use Module Instructions
- **Module-specific logic**: Use the relevant module instruction file
- **Cross-cutting concerns**: Check shared.instructions.md first
- **API design**: Reference api-designer.instructions.md
- **Testing infrastructure**: Use simulator.instructions.md

### When to Use File-Type Instructions
- **Language patterns**: python.instructions.md for Python code
- **Testing**: tests.instructions.md for all test files
- **Infrastructure**: dockerfile.instructions.md, yaml.instructions.md
- **Data**: migrations.instructions.md, sql.instructions.md
- **Messaging**: kafka-celery.instructions.md
- **APIs**: openapi.instructions.md
- **Automation**: scripts.instructions.md

### Priority Order
1. **Module instructions** (most specific)
2. **File-type instructions** (language/framework patterns)
3. **Root copilot-instructions.md** (general project guidelines)

## Contributing

### Adding New Instructions
1. Copy `_template.instructions.md` as a starting point
2. Follow SOLID principles:
   - **Single Responsibility**: One concern per file
   - **Open/Closed**: Extensible without modification
   - **Liskov Substitution**: Consistent format across files
   - **Interface Segregation**: No irrelevant information
   - **Dependency Inversion**: Abstract patterns over implementations

3. Use clean, procedural language (no agent-like elements)
4. Include code examples with proper context
5. Add testing and code review checklists
6. Update this README.md with the new file

### File Naming Convention
- **Modules**: `<module_name>.instructions.md`
- **File Types**: `<filetype>.instructions.md`
- **Templates**: `_template.instructions.md`

## Quick Reference

### Core Modules
| Module | Scope | Key Patterns |
|--------|-------|--------------|
| [Orders](modules/orders.instructions.md) | Order lifecycle | State machine, idempotency |
| [Restaurants](modules/restaurants.instructions.md) | Menu management | Cache-aside, versioning |
| [Tracking](modules/tracking.instructions.md) | GPS processing | Event streaming, Redis TTL |
| [Payments](modules/payments.instructions.md) | Payment flow | Circuit breaker, retry logic |
| [Users](modules/users.instructions.md) | Authentication | JWT, RBAC, bcrypt |
| [Shared](modules/shared.instructions.md) | Common utilities | Connection pooling, logging |
| [API Designer](modules/api-designer.instructions.md) | REST APIs | Pagination, error schemas |
| [Simulator](modules/simulator.instructions.md) | Load testing | GPS simulation, throughput |

### File Types
| File Type | Purpose | Key Requirements |
|-----------|---------|------------------|
| [Python](file-types/python.instructions.md) | Application code | Async, type hints, timeouts |
| [Tests](file-types/tests.instructions.md) | Test files | >80% coverage, mocking |
| [Migrations](file-types/migrations.instructions.md) | Schema changes | Idempotent, indexed |
| [Dockerfile](file-types/dockerfile.instructions.md) | Containers | Multi-stage, security |
| [YAML](file-types/yaml.instructions.md) | Configuration | Validation, formatting |
| [OpenAPI](file-types/openapi.instructions.md) | API specs | Contract testing |
| [Kafka/Celery](file-types/kafka-celery.instructions.md) | Messaging | Consumer groups, retries |
| [SQL](file-types/sql.instructions.md) | Queries | Optimization, security |
| [Scripts](file-types/scripts.instructions.md) | Automation | Error handling, logging |

## Maintenance

### Regular Updates
- Review instruction files quarterly
- Update performance targets as system evolves
- Add new patterns as they're established
- Remove deprecated guidelines

### Validation
- All instruction files should be self-contained
- Cross-references should use relative links
- Code examples should be runnable and tested
- Checklists should be complete and actionable

---

**Project Root**: [../copilot-instructions.md](../copilot-instructions.md)  
**Template**: [_template.instructions.md](_template.instructions.md)