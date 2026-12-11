from expressway.vehicles import Box, owner_of


def test_plate_inside_one_vehicle():
    cars = [Box(0, 0, 100, 100), Box(200, 0, 300, 100)]
    assert owner_of(Box(220, 70, 260, 85), cars) == 1


def test_plate_outside_every_vehicle():
    assert owner_of(Box(500, 500, 540, 520), [Box(0, 0, 100, 100)]) is None


def test_nearer_vehicle_wins_when_boxes_overlap():
    bus = Box(0, 0, 400, 300)
    car_in_front = Box(100, 150, 250, 300)
    assert owner_of(Box(150, 260, 200, 280), [bus, car_in_front]) == 1


def test_box_helpers():
    b = Box(10, 20, 30, 60)
    assert b.area == 800
    assert b.center == (20, 40)
    assert b.as_ints() == (10, 20, 30, 60)
