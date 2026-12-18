namespace svc;

// Customer service data of a fictitious office supplies retailer. Seed data (synthetic) in db/data/*.csv.

entity Customers {
  key ID    : String(10);
      name  : String(80);
      email : String(120);
      zip   : String(10);
      city  : String(60);
}

entity Products {
  key ID    : String(10);
      name  : String(80);
      price : Decimal(9, 2);
}

entity SalesOrders {
  key ID            : String(10);
      customer_ID   : String(10);
      status        : String(12); // open | shipped | delivered | cancelled
      orderDate     : Date;
      deliveredDate : Date;
      payment       : String(20);
      shipStreet    : String(80);
      shipZip       : String(10);
      shipCity      : String(60);
      cancelReason  : String(200);
}

entity SalesOrderItems {
  key order_ID    : String(10);
  key itemNo      : Integer;
      product_ID  : String(10);
      description : String(80);
      quantity    : Integer;
      unitPrice   : Decimal(9, 2);
      returnedQty : Integer default 0;
}

entity Returns {
  key ID       : Integer;
      order_ID : String(10);
      itemNo   : Integer;
      quantity : Integer;
      reason   : String(200);
      refund   : Decimal(9, 2);
      refundTo : String(20);
}

// handover to a human service clerk
entity Escalations {
  key ID          : Integer;
      customer_ID : String(10);
      order_ID    : String(10);
      summary     : String(1000);
      status      : String(10) default 'open';
}
