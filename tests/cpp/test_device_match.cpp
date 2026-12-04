#include "Hydra10Device.h"

#include <cassert>
#include <iostream>

int main()
{
    assert(matches_hydra10(0x258A, 0x010C, 1, 0xFF00, 0x0001, "Hydra 10"));
    assert(matches_hydra10(0x258A, 0x010C, 1, 0x0000, 0x0000, "Hydra 10"));
    assert(!matches_hydra10(0x258A, 0x010C, 0, 0xFF00, 0x0001, "Hydra 10"));
    assert(!matches_hydra10(0x258A, 0x010C, 1, 0xFF00, 0x0001, "AULA F75"));
    assert(!matches_hydra10(0x258A, 0x010C, 1, 0xFF00, 0x0001, "Redragon K686"));
    assert(!matches_hydra10(0x3554, 0xFA09, 1, 0xFF00, 0x0001, "Hydra 10"));

    std::cout << "device match tests passed\n";
    return 0;
}
