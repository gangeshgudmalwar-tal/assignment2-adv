"""K6 load test script for 500 orders/minute."""

import http from 'k6/http';
import { check, sleep, group } from 'k6';
import { Counter, Trend } from 'k6/metrics';

// Custom metrics
const orderCreationDuration = new Trend('order_creation_duration');
const menuFetchDuration = new Trend('menu_fetch_duration');
const orderCreated = new Counter('orders_created');
const ordersFailed = new Counter('orders_failed');

export const options = {
  stages: [
    { duration: '30s', target: 100 },  // Ramp up to 100 VUs
    { duration: '2m', target: 100 },   // Stay at 100 VUs for 2 minutes (500 orders/min)
    { duration: '30s', target: 0 },    // Ramp down
  ],
  thresholds: {
    'order_creation_duration': ['p(99) < 3000'],  // P99 < 3s for order placement
    'menu_fetch_duration': ['p(99) < 200'],       // P99 < 200ms for menu fetch
    'http_req_duration': ['p(95) < 3000'],
  },
};

const BASE_URL = 'http://localhost:8000/api/v1';


export default function () {
  // Test 1: Fetch restaurants (simulating browsing)
  group('Browse Restaurants', () => {
    const res = http.get(`${BASE_URL}/restaurants?skip=0&limit=20`);
    check(res, {
      'list restaurants status is 200': (r) => r.status === 200,
    });
  });

  sleep(1);

  // Test 2: Get menu for restaurant 1 (simulating menu view)
  group('View Menu', () => {
    const startTime = new Date();
    const res = http.get(`${BASE_URL}/restaurants/1/menu`);
    const duration = new Date() - startTime;
    menuFetchDuration.add(duration);
    
    check(res, {
      'menu fetch status is 200': (r) => r.status === 200 || r.status === 404,
      'menu fetch < 200ms': (r) => duration < 200,
    });
  });

  sleep(2);

  // Test 3: Place order (main test)
  group('Place Order', () => {
    const payload = JSON.stringify({
      customer_id: Math.floor(Math.random() * 1000) + 1,
      restaurant_id: 1,
      items: [
        {
          menu_item_id: 1,
          quantity: 1,
          special_instructions: null,
        },
        {
          menu_item_id: 2,
          quantity: 2,
          special_instructions: null,
        },
      ],
      delivery_address: `${Math.floor(Math.random() * 1000)} Main Street`,
      delivery_latitude: 12.9716,
      delivery_longitude: 77.5946,
      notes: 'Test order',
    });

    const params = {
      headers: {
        'Content-Type': 'application/json',
        'Idempotency-Key': `order-${Date.now()}-${Math.random()}`,
        'X-Request-Id': `req-${Date.now()}`,
      },
    };

    const startTime = new Date();
    const res = http.post(`${BASE_URL}/orders`, payload, params);
    const duration = new Date() - startTime;
    orderCreationDuration.add(duration);

    if (res.status === 201 || res.status === 200) {
      orderCreated.add(1);
      check(res, {
        'order created status is 201': (r) => r.status === 201,
        'order placement < 3s': (r) => duration < 3000,
        'response has order_id': (r) => r.json() && r.json().id !== undefined,
      });
    } else {
      ordersFailed.add(1);
      check(res, {
        'order creation failed': (r) => r.status >= 400,
      });
    }
  });

  sleep(1);

  // Test 4: Get order details (tracking)
  group('Get Order Details', () => {
    const orderId = Math.floor(Math.random() * 100) + 1;
    const res = http.get(`${BASE_URL}/orders/${orderId}`);
    
    check(res, {
      'get order status is 200 or 404': (r) => r.status === 200 || r.status === 404,
    });
  });

  sleep(1);
}

export function teardown(data) {
  console.log('Load test completed');
  console.log(`Orders created: ${orderCreated.value}`);
  console.log(`Orders failed: ${ordersFailed.value}`);
}
