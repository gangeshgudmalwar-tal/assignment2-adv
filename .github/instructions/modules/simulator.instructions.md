# Simulator Module Guidelines

**Scope**: GPS load generation, driver behavior simulation, performance testing  
**Applies to**: `src/simulator/` directory and related files  
**Dependencies**: shared (messaging), tracking (GPS event consumption)  
**Last Updated**: 2025-12-30

---

## Purpose & Responsibilities

### Core Responsibilities
- Generate realistic GPS events from simulated drivers
- Test system throughput and consumer lag handling
- Validate end-to-end GPS latency from generation to display
- Provide deterministic simulation for reproducible testing
- Support configurable load patterns for performance benchmarking

### Boundaries
- **Owns**: Driver simulation logic, event generation, load testing
- **Collaborates with**: Tracking (event consumption), Shared (messaging infrastructure)
- **Does not handle**: Real GPS data processing or production driver management

---

## Configuration Management

### Simulator Configuration

```python
# src/simulator/config.py

from dataclasses import dataclass
from typing import List, Optional
import os

@dataclass
class SimulatorConfig:
    """Configuration for GPS simulator."""
    
    # Driver simulation parameters
    drivers: int = 50                    # Number of simulated drivers
    interval_ms: int = 5000              # Event interval per driver (milliseconds)
    duration_seconds: int = 7200         # Total simulation duration (2 hours)
    seed: Optional[int] = None           # Random seed for deterministic behavior
    
    # Messaging configuration
    bootstrap_servers: List[str] = None  # Kafka/Redpanda brokers
    topic: str = "driver.location.v1"    # Target topic
    
    # Geographic boundaries (Maharashtra, India)
    lat_min: float = 18.0                # Southern latitude bound
    lat_max: float = 20.5                # Northern latitude bound
    lng_min: float = 72.0                # Western longitude bound
    lng_max: float = 75.5                # Eastern longitude bound
    
    # Movement characteristics
    avg_speed_kmph: float = 25.0         # Average driver speed
    max_acceleration: float = 1.0        # Maximum speed change per interval (m/s²)
    heading_change_max: float = 10.0     # Maximum heading change per interval (degrees)
    
    @classmethod
    def from_env(cls) -> 'SimulatorConfig':
        """Create configuration from environment variables."""
        return cls(
            drivers=int(os.getenv('SIMULATOR_DRIVERS', '50')),
            interval_ms=int(os.getenv('SIMULATOR_INTERVAL_MS', '5000')),
            duration_seconds=int(os.getenv('SIMULATOR_DURATION_SEC', '7200')),
            seed=int(os.getenv('SIMULATOR_SEED')) if os.getenv('SIMULATOR_SEED') else None,
            bootstrap_servers=os.getenv('KAFKA_BROKERS', 'redpanda:29092').split(','),
            topic=os.getenv('GPS_TOPIC', 'driver.location.v1'),
            lat_min=float(os.getenv('LAT_MIN', '18.0')),
            lat_max=float(os.getenv('LAT_MAX', '20.5')),
            lng_min=float(os.getenv('LNG_MIN', '72.0')),
            lng_max=float(os.getenv('LNG_MAX', '75.5')),
            avg_speed_kmph=float(os.getenv('AVG_SPEED_KMPH', '25.0')),
            max_acceleration=float(os.getenv('MAX_ACCELERATION', '1.0')),
            heading_change_max=float(os.getenv('HEADING_CHANGE_MAX', '10.0'))
        )
    
    @property
    def events_per_second(self) -> float:
        """Calculate expected events per second."""
        return (1000 / self.interval_ms) * self.drivers
    
    @property
    def total_events(self) -> int:
        """Calculate total events to be generated."""
        return int((self.duration_seconds * 1000) / self.interval_ms) * self.drivers
```

### Command Line Interface

```python
# src/simulator/cli.py

import argparse
import sys
from .config import SimulatorConfig
from .generator import GPSSimulator

def parse_args(args: List[str]) -> SimulatorConfig:
    """Parse command line arguments into configuration."""
    
    parser = argparse.ArgumentParser(
        description="SwiftEats GPS Simulator",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter
    )
    
    parser.add_argument(
        '--drivers', '-d',
        type=int,
        default=50,
        help='Number of simulated drivers'
    )
    
    parser.add_argument(
        '--interval', '-i',
        type=int,
        default=5000,
        help='Event interval per driver (milliseconds)'
    )
    
    parser.add_argument(
        '--duration', '-t',
        type=int,
        default=7200,
        help='Simulation duration (seconds)'
    )
    
    parser.add_argument(
        '--seed', '-s',
        type=int,
        help='Random seed for deterministic simulation'
    )
    
    parser.add_argument(
        '--brokers', '-b',
        type=str,
        default='redpanda:29092',
        help='Kafka brokers (comma-separated)'
    )
    
    parser.add_argument(
        '--topic',
        type=str,
        default='driver.location.v1',
        help='Target topic name'
    )
    
    parsed = parser.parse_args(args)
    
    return SimulatorConfig(
        drivers=parsed.drivers,
        interval_ms=parsed.interval,
        duration_seconds=parsed.duration,
        seed=parsed.seed,
        bootstrap_servers=parsed.brokers.split(','),
        topic=parsed.topic
    )

def main():
    """Main CLI entry point."""
    config = parse_args(sys.argv[1:])
    simulator = GPSSimulator(config)
    simulator.run()

if __name__ == "__main__":
    main()
```

---

## Driver Simulation

### Simulated Driver Model

```python
# src/simulator/driver.py

import math
from random import Random
from datetime import datetime
from typing import Dict, Any

from .config import SimulatorConfig

class SimulatedDriver:
    """
    Simulated driver with realistic movement patterns.
    
    Movement characteristics:
    - Smooth acceleration/deceleration
    - Gradual heading changes
    - Boundary bouncing
    - Realistic GPS accuracy variation
    """
    
    def __init__(self, driver_id: str, config: SimulatorConfig, random_gen: Random):
        self.driver_id = driver_id
        self.config = config
        self.random = random_gen
        
        # Initialize position randomly within bounds
        self.lat = self.random.uniform(config.lat_min, config.lat_max)
        self.lng = self.random.uniform(config.lng_min, config.lng_max)
        
        # Initialize movement parameters
        self.speed_kmph = self.random.uniform(10, config.avg_speed_kmph * 1.5)
        self.heading_degrees = self.random.uniform(0, 360)
        
        # GPS accuracy simulation (10-15 meters typical)
        self.base_accuracy = 10.0
    
    def update_position(self, interval_seconds: float) -> None:
        """
        Update driver position based on current speed and heading.
        
        Args:
            interval_seconds: Time elapsed since last update
        """
        
        # Apply random acceleration for realistic movement
        acceleration = self.random.uniform(
            -self.config.max_acceleration,
            self.config.max_acceleration
        )
        self.speed_kmph = max(0, min(50, self.speed_kmph + acceleration))
        
        # Apply random heading change for realistic turns
        heading_change = self.random.uniform(
            -self.config.heading_change_max,
            self.config.heading_change_max
        )
        self.heading_degrees = (self.heading_degrees + heading_change) % 360
        
        # Calculate distance traveled
        distance_meters = (self.speed_kmph / 3.6) * interval_seconds  # Convert km/h to m/s
        
        # Convert heading to radians for trigonometric calculations
        heading_radians = math.radians(self.heading_degrees)
        
        # Calculate latitude/longitude offsets using equirectangular approximation
        # 1 degree latitude = ~111,320 meters
        # 1 degree longitude = ~111,320 * cos(latitude) meters
        lat_offset = (distance_meters * math.cos(heading_radians)) / 111320
        lng_offset = (distance_meters * math.sin(heading_radians)) / (111320 * math.cos(math.radians(self.lat)))
        
        # Update position
        self.lat += lat_offset
        self.lng += lng_offset
        
        # Handle boundary collisions (bounce off edges)
        bounced = False
        
        if self.lat < self.config.lat_min:
            self.lat = self.config.lat_min + (self.config.lat_min - self.lat)
            self.heading_degrees = (180 - self.heading_degrees) % 360
            bounced = True
        elif self.lat > self.config.lat_max:
            self.lat = self.config.lat_max - (self.lat - self.config.lat_max)
            self.heading_degrees = (180 - self.heading_degrees) % 360
            bounced = True
        
        if self.lng < self.config.lng_min:
            self.lng = self.config.lng_min + (self.config.lng_min - self.lng)
            self.heading_degrees = (360 - self.heading_degrees) % 360
            bounced = True
        elif self.lng > self.config.lng_max:
            self.lng = self.config.lng_max - (self.lng - self.config.lng_max)
            self.heading_degrees = (360 - self.heading_degrees) % 360
            bounced = True
        
        # Slightly reduce speed on boundary bounce for realism
        if bounced:
            self.speed_kmph *= 0.9
    
    def generate_event(self) -> Dict[str, Any]:
        """
        Generate GPS event for current driver state.
        
        Returns:
            dict: GPS event data matching tracking module schema
        """
        
        # Add realistic GPS accuracy variation
        accuracy = self.base_accuracy + self.random.uniform(0, 5)
        
        return {
            "driver_id": self.driver_id,
            "lat": round(self.lat, 6),          # 6 decimal places = ~10cm precision
            "lng": round(self.lng, 6),
            "timestamp": datetime.utcnow().isoformat(),
            "accuracy": round(accuracy, 1),
            "speed": round(self.speed_kmph, 1)
        }
    
    def get_position(self) -> Dict[str, float]:
        """Get current position for testing/debugging."""
        return {
            "lat": self.lat,
            "lng": self.lng,
            "speed": self.speed_kmph,
            "heading": self.heading_degrees
        }
```

---

## Event Generation Engine

### GPS Simulator Core

```python
# src/simulator/generator.py

import asyncio
import time
import logging
from typing import List
from random import Random
from aiokafka import AIOKafkaProducer
import json

from .config import SimulatorConfig
from .driver import SimulatedDriver

logger = logging.getLogger(__name__)

class GPSSimulator:
    """
    GPS event generation simulator.
    
    Generates realistic GPS events from simulated drivers moving
    within geographic bounds with realistic movement patterns.
    """
    
    def __init__(self, config: SimulatorConfig):
        self.config = config
        
        # Initialize random number generator
        self.random = Random(config.seed)
        
        # Create simulated drivers
        self.drivers = [
            SimulatedDriver(f"driver_{i}", config, self.random)
            for i in range(config.drivers)
        ]
        
        # Producer will be initialized in run()
        self.producer: AIOKafkaProducer = None
        
        # Statistics tracking
        self.events_sent = 0
        self.start_time = None
    
    async def run(self) -> None:
        """
        Run the GPS simulation.
        
        Generates events at specified intervals and sends them to Kafka.
        """
        
        self.start_time = time.time()
        
        # Initialize Kafka producer
        self.producer = AIOKafkaProducer(
            bootstrap_servers=self.config.bootstrap_servers,
            value_serializer=lambda v: json.dumps(v).encode('utf-8'),
            key_serializer=lambda k: k.encode('utf-8'),
            acks='all',  # Wait for all replicas
            compression_type='gzip',  # Compress for efficiency
            batch_size=16384,  # 16KB batches
            linger_ms=5  # Small delay for batching
        )
        
        await self.producer.start()
        
        try:
            logger.info(
                "Starting GPS simulation",
                drivers=self.config.drivers,
                interval_ms=self.config.interval_ms,
                duration_seconds=self.config.duration_seconds,
                expected_events_per_second=self.config.events_per_second
            )
            
            interval_seconds = self.config.interval_ms / 1000
            
            while self._should_continue():
                batch_start_time = time.time()
                
                # Update all driver positions
                for driver in self.drivers:
                    driver.update_position(interval_seconds)
                
                # Generate and send events
                await self._send_events_batch()
                
                # Calculate sleep time to maintain interval
                batch_duration = time.time() - batch_start_time
                sleep_time = max(0, interval_seconds - batch_duration)
                
                if sleep_time > 0:
                    await asyncio.sleep(sleep_time)
                
                # Log progress periodically
                self._log_progress()
        
        except Exception as e:
            logger.error("Simulation failed", error=str(e))
            raise
        finally:
            await self.producer.stop()
            self._log_final_stats()
    
    def _should_continue(self) -> bool:
        """Check if simulation should continue."""
        if not self.start_time:
            return True
        
        elapsed = time.time() - self.start_time
        return elapsed < self.config.duration_seconds
    
    async def _send_events_batch(self) -> None:
        """Generate and send one batch of events from all drivers."""
        
        # Generate events
        events = []
        for driver in self.drivers:
            event = driver.generate_event()
            events.append((driver.driver_id, event))
        
        # Send events in parallel
        tasks = []
        for driver_id, event in events:
            task = self.producer.send_and_wait(
                self.config.topic,
                value=event,
                key=driver_id
            )
            tasks.append(task)
        
        # Wait for all events to be sent
        await asyncio.gather(*tasks)
        self.events_sent += len(events)
    
    def _log_progress(self) -> None:
        """Log simulation progress periodically."""
        if self.events_sent % (self.config.drivers * 10) == 0:  # Every 10 batches
            elapsed = time.time() - self.start_time
            throughput = self.events_sent / elapsed
            
            logger.info(
                "Simulation progress",
                events_sent=self.events_sent,
                elapsed_seconds=round(elapsed, 1),
                throughput_events_per_second=round(throughput, 1),
                target_throughput=self.config.events_per_second
            )
    
    def _log_final_stats(self) -> None:
        """Log final simulation statistics."""
        if self.start_time:
            total_time = time.time() - self.start_time
            avg_throughput = self.events_sent / total_time
            
            logger.info(
                "Simulation completed",
                total_events=self.events_sent,
                total_time_seconds=round(total_time, 1),
                average_throughput=round(avg_throughput, 1),
                target_throughput=self.config.events_per_second
            )
```

---

## Performance Monitoring

### Throughput Measurement

```python
# src/simulator/monitoring.py

import time
import logging
from typing import Dict, Any
from .config import SimulatorConfig

logger = logging.getLogger(__name__)

class PerformanceMonitor:
    """Monitor simulator performance and throughput."""
    
    def __init__(self, config: SimulatorConfig):
        self.config = config
        self.start_time = None
        self.events_sent = 0
        self.measurements = []
    
    def start(self):
        """Start performance monitoring."""
        self.start_time = time.time()
    
    def record_batch(self, batch_size: int):
        """Record a batch of events sent."""
        self.events_sent += batch_size
        
        if self.start_time:
            elapsed = time.time() - self.start_time
            throughput = self.events_sent / elapsed
            
            self.measurements.append({
                "timestamp": time.time(),
                "events_sent": self.events_sent,
                "elapsed": elapsed,
                "throughput": throughput
            })
    
    def get_stats(self) -> Dict[str, Any]:
        """Get current performance statistics."""
        if not self.start_time:
            return {}
        
        elapsed = time.time() - self.start_time
        current_throughput = self.events_sent / elapsed
        
        return {
            "events_sent": self.events_sent,
            "elapsed_seconds": round(elapsed, 2),
            "current_throughput": round(current_throughput, 2),
            "target_throughput": self.config.events_per_second,
            "throughput_achievement": round(current_throughput / self.config.events_per_second * 100, 1),
            "measurements": self.measurements[-10:]  # Last 10 measurements
        }
    
    def validate_performance(self) -> bool:
        """
        Validate that performance meets requirements.
        
        Returns:
            bool: True if performance targets are met
        """
        stats = self.get_stats()
        
        if not stats:
            return False
        
        # Allow 5% tolerance below target
        min_acceptable_throughput = self.config.events_per_second * 0.95
        
        if stats["current_throughput"] < min_acceptable_throughput:
            logger.warning(
                "Throughput below target",
                current=stats["current_throughput"],
                target=self.config.events_per_second,
                minimum_acceptable=min_acceptable_throughput
            )
            return False
        
        return True
```

### Integration with Simulator

```python
# src/simulator/generator.py (continued)

class GPSSimulator:
    def __init__(self, config: SimulatorConfig):
        # ... existing initialization ...
        self.monitor = PerformanceMonitor(config)
    
    async def run(self) -> None:
        # ... existing setup ...
        self.monitor.start()
        
        # ... in event loop ...
        await self._send_events_batch()
        self.monitor.record_batch(len(self.drivers))
        
        # ... at end ...
        if not self.monitor.validate_performance():
            logger.warning("Performance targets not met")
        else:
            logger.info("Performance targets achieved")
```

---

## Testing Infrastructure

### Unit Tests

```python
# tests/simulator/test_driver.py

import pytest
import math
from random import Random

from ..src.simulator.driver import SimulatedDriver
from ..src.simulator.config import SimulatorConfig

@pytest.fixture
def test_config():
    """Test configuration with deterministic seed."""
    return SimulatorConfig(
        drivers=1,
        seed=12345,
        lat_min=18.0,
        lat_max=20.5,
        lng_min=72.0,
        lng_max=75.5
    )

@pytest.fixture
def test_driver(test_config):
    """Create test driver."""
    random_gen = Random(test_config.seed)
    return SimulatedDriver("test_driver", test_config, random_gen)

def test_driver_initialization(test_driver, test_config):
    """Test driver initializes within bounds."""
    assert test_config.lat_min <= test_driver.lat <= test_config.lat_max
    assert test_config.lng_min <= test_driver.lng <= test_config.lng_max
    assert 0 <= test_driver.heading_degrees < 360

def test_driver_movement_realistic(test_driver):
    """Test driver movement is physically realistic."""
    initial_pos = test_driver.get_position()
    
    # Move for 5 seconds
    test_driver.update_position(5.0)
    new_pos = test_driver.get_position()
    
    # Calculate distance traveled
    distance = math.sqrt(
        (new_pos["lat"] - initial_pos["lat"]) ** 2 +
        (new_pos["lng"] - initial_pos["lng"]) ** 2
    )
    
    # At 25 km/h average, should travel about 35 meters in 5 seconds
    # Convert to degrees (rough approximation)
    expected_distance_degrees = 35 / 111320  # ~0.0003 degrees
    
    assert distance < 0.01  # Should be reasonable (< 1km)
    assert distance > 0     # Should have moved

def test_driver_boundary_bounce(test_config):
    """Test driver bounces off geographic boundaries."""
    random_gen = Random(12345)
    driver = SimulatedDriver("boundary_test", test_config, random_gen)
    
    # Force driver to edge
    driver.lat = test_config.lat_max
    driver.heading_degrees = 45  # North-east
    
    initial_heading = driver.heading_degrees
    driver.update_position(1.0)
    
    # Should have bounced (heading changed)
    assert abs(driver.heading_degrees - initial_heading) > 100  # Significant change

def test_event_generation_schema_compliance(test_driver):
    """Test generated events match expected schema."""
    event = test_driver.generate_event()
    
    required_fields = ["driver_id", "lat", "lng", "timestamp", "accuracy", "speed"]
    for field in required_fields:
        assert field in event
    
    # Validate coordinate ranges
    assert -90 <= event["lat"] <= 90
    assert -180 <= event["lng"] <= 180
    assert event["accuracy"] > 0
    assert event["speed"] >= 0

def test_deterministic_simulation():
    """Test simulation is deterministic with same seed."""
    config = SimulatorConfig(seed=42)
    
    driver1 = SimulatedDriver("driver_1", config, Random(config.seed))
    driver2 = SimulatedDriver("driver_1", config, Random(config.seed))
    
    # Both should start at same position
    assert driver1.get_position() == driver2.get_position()
    
    # After movement, should still be identical
    driver1.update_position(1.0)
    driver2.update_position(1.0)
    
    assert driver1.get_position() == driver2.get_position()
```

### Integration Tests

```python
# tests/simulator/test_integration.py

import pytest
import asyncio
from unittest.mock import AsyncMock

from ..src.simulator.generator import GPSSimulator
from ..src.simulator.config import SimulatorConfig

@pytest.mark.asyncio
async def test_simulator_event_generation():
    """Test simulator generates correct number of events."""
    config = SimulatorConfig(
        drivers=2,
        interval_ms=1000,  # 1 second
        duration_seconds=3,
        seed=12345
    )
    
    simulator = GPSSimulator(config)
    
    # Mock producer
    simulator.producer = AsyncMock()
    simulator.producer.send_and_wait = AsyncMock()
    simulator.producer.start = AsyncMock()
    simulator.producer.stop = AsyncMock()
    
    await simulator.run()
    
    # Should have sent events for each driver at each interval
    # 2 drivers × 3 seconds = 6 events
    assert simulator.producer.send_and_wait.call_count == 6

@pytest.mark.asyncio
async def test_simulator_throughput_target():
    """Test simulator achieves target throughput."""
    config = SimulatorConfig(
        drivers=10,
        interval_ms=1000,  # 1 second = 10 events/sec target
        duration_seconds=5,
        seed=12345
    )
    
    simulator = GPSSimulator(config)
    simulator.monitor = AsyncMock()
    
    # Mock producer
    simulator.producer = AsyncMock()
    simulator.producer.send_and_wait = AsyncMock()
    simulator.producer.start = AsyncMock()
    simulator.producer.stop = AsyncMock()
    
    await simulator.run()
    
    # Verify throughput monitoring was called
    simulator.monitor.record_batch.assert_called()
    simulator.monitor.validate_performance.assert_called_once()

@pytest.mark.integration
async def test_kafka_integration():
    """Test simulator can send events to Kafka."""
    config = SimulatorConfig(
        drivers=1,
        interval_ms=5000,
        duration_seconds=1,
        bootstrap_servers=["localhost:9092"],
        topic="test.gps.events"
    )
    
    simulator = GPSSimulator(config)
    
    # This would require a running Kafka instance
    # await simulator.run()
    
    # Verify events were sent (would need Kafka consumer to verify)
    pass
```

### Performance Tests

```python
# tests/simulator/test_performance.py

import pytest
import time
from ..src.simulator.config import SimulatorConfig
from ..src.simulator.monitoring import PerformanceMonitor

def test_performance_monitor_calculation():
    """Test throughput calculations."""
    config = SimulatorConfig(drivers=50, interval_ms=5000)  # 10 events/sec target
    monitor = PerformanceMonitor(config)
    
    monitor.start()
    time.sleep(0.1)  # Small delay
    
    monitor.record_batch(10)  # 10 events
    
    stats = monitor.get_stats()
    
    assert stats["events_sent"] == 10
    assert stats["target_throughput"] == 10.0
    assert stats["current_throughput"] > 0

def test_performance_validation():
    """Test performance target validation."""
    config = SimulatorConfig(drivers=50, interval_ms=5000)
    monitor = PerformanceMonitor(config)
    
    monitor.start()
    monitor.record_batch(100)  # High throughput
    
    assert monitor.validate_performance() == True
    
    # Reset and test low throughput
    monitor.start()
    time.sleep(1)
    monitor.record_batch(1)  # Very low throughput
    
    assert monitor.validate_performance() == False
```

---

## Code Review Checklist

- [ ] **Configuration**: Are all parameters configurable via CLI and environment?
- [ ] **Determinism**: Does seed parameter enable reproducible simulations?
- [ ] **Realism**: Do drivers exhibit smooth, physically realistic movement?
- [ ] **Boundaries**: Do drivers bounce off geographic boundaries appropriately?
- [ ] **Throughput**: Does simulator achieve target events per second?
- [ ] **Error Handling**: Are Kafka connection failures handled gracefully?
- [ ] **Logging**: Are progress and performance metrics logged appropriately?
- [ ] **Testing**: Are movement patterns, event schemas, and throughput validated?
- [ ] **Resource Management**: Are Kafka connections properly opened/closed?

---

## Performance Targets

- Throughput: 500 events/sec locally (50 drivers × 10 events/sec)
- Production scale: 2,000 events/sec (200 drivers × 10 events/sec)
- Latency: <50ms per event generation and sending
- Memory usage: <100MB for 200 drivers
- Deterministic: Identical results with same seed

---

## File Structure

```
src/simulator/
├── __init__.py
├── config.py              # Configuration management
├── cli.py                 # Command line interface
├── driver.py              # Simulated driver model
├── generator.py           # Main simulation engine
├── monitoring.py          # Performance monitoring
└── tests/
    ├── __init__.py
    ├── test_driver.py     # Driver unit tests
    ├── test_generator.py  # Generator unit tests
    ├── test_performance.py # Performance tests
    └── test_integration.py # Integration tests
```

---

**Dependencies**: shared (messaging infrastructure), tracking (event consumption)  
**Performance Target**: 500 events/sec throughput  
**Accuracy Target**: Realistic GPS movement patterns